"""MechDog CATIA V5 assembly-constraint probe v2 (Python / COM) - real geometry.

v1 (2026-12-26) proved that fix / coincidence / offset / angle between DATUM
PLANES work through COM when the elements are References built with
Product.CreateReferenceFromName(...). Real cross-CAD mates reference FACES and
AXES of solids, which need BRep reference names. v2 measures exactly that:

  Parts (built by the probe, never saved):
    BLOCK  60 x 40 x 20 mm pad, with a through hole D10 at the centre
    PIN    D10 x 40 mm cylinder pad
  Step 1 - enumerate solid faces in each PART document (Selection.Search),
           measure area / centre of gravity, classify: block top face, block
           hole face, pin lateral face, pin bottom face.
  Step 2 - TRIAL assembly: for each candidate convention, create the
           constraint, record Type / Status, then remove it:
             coaxial : code 2 on "Axis:(<face>)", code 2 on faces,
                       code 3 on faces, code 3 on "Axis:(<face>)"
             contact : code 20 (surface contact), code 2 (coincidence),
                       code 1 (offset = 0)  between block top and pin bottom
  Step 3 - SOLVE assembly (fresh parts): fix BLOCK, misplace PIN on purpose
           (translate 17/9/31 mm + rotate 15 deg about X), add the first
           working coaxial + contact conventions, Update, read PIN pose and
           check: axis vertical, axis through (0,0), bottom face at z = 20.
  Step 4 - diagnostic: what a face looks like when searched in the PRODUCT
           document (Reference.DisplayName / Value.Name), for MCP authors.

Safety: refuses to run if any open document has unsaved changes; only creates
new documents; never saves; closes only what it created (unless --keep-open);
records every document name before and after.

Usage:
    python mechdog_asm_probe_v2.py [--out result.json] [--keep-open]
Requires: CATIA V5 already running, Python 3.8+, pywin32.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import platform
import sys
import time
import traceback

PROBE = "mechdog_asm_probe_v2.py v2.1"

POSITION_SCRIPT = (
    "Public Function position_components(p)\n"
    "    Dim a(11)\n"
    "    p.GetComponents a\n"
    "    position_components = a\n"
    "End Function\n"
)
FACE_INFO_SCRIPT = (
    "Public Function face_info(doc, ref)\n"
    "    Dim spa, m, c(2), out(4)\n"
    "    Set spa = doc.GetWorkbench(\"SPAWorkbench\")\n"
    "    Set m = spa.GetMeasurable(ref)\n"
    "    out(0) = m.Area\n"
    "    m.GetCOG c\n"
    "    out(1) = c(0)\n"
    "    out(2) = c(1)\n"
    "    out(3) = c(2)\n"
    "    out(4) = -1\n"
    "    On Error Resume Next\n"
    "    out(4) = m.GeometryName\n"
    "    face_info = out\n"
    "End Function\n"
)
FACE_SEARCH = ("Topology.Face,sel", "拓扑.面,sel")  # English, then Simplified Chinese
CONSTRUCTION_MARKERS = ("Wire", "Border")

BLOCK = {"x": 60.0, "y": 40.0, "h": 20.0, "hole_r": 5.0}
PIN = {"r": 5.0, "h": 40.0}
MISPLACE_DEG = 15.0
MISPLACE_T = (17.0, 9.0, 31.0)


def com_err(exc: BaseException) -> dict:
    info = {"type": type(exc).__name__, "text": str(exc)[:400]}
    args = getattr(exc, "args", ())
    if len(args) >= 2 and isinstance(args[0], int):
        info["hresult"] = "0x%08X" % (args[0] & 0xFFFFFFFF)
        info["message"] = args[1]
        if len(args) >= 3 and args[2]:
            try:
                info["source"] = args[2][1]
                info["description"] = args[2][2]
                if isinstance(args[2][5], int):
                    info["scode"] = "0x%08X" % (args[2][5] & 0xFFFFFFFF)
            except Exception:  # noqa: BLE001
                pass
    return info


def list_docs(app) -> list:
    docs = []
    try:
        for i in range(1, int(app.Documents.Count) + 1):
            d = app.Documents.Item(i)
            entry = {}
            for attr in ("Name", "FullName", "Saved"):
                try:
                    v = getattr(d, attr)
                    entry[attr] = v if attr == "Saved" else str(v)
                except Exception:  # noqa: BLE001
                    entry[attr] = None
            docs.append(entry)
    except Exception:  # noqa: BLE001
        pass
    return docs


class Probe:
    def __init__(self, app):
        self.app = app
        self.log: list[dict] = []
        self.created_docs: list = []      # part documents
        self.created_products: list = []  # product documents (closed first)
        self.created_names: list[str] = []

    # ------------------------------------------------------------ recording
    def rec(self, stage: str, step: str, ok: bool, **extra) -> bool:
        entry = {"stage": stage, "step": step, "ok": ok}
        entry.update(extra)
        self.log.append(entry)
        detail = ""
        if not ok and "error" in extra:
            e = extra["error"]
            detail = "  %s %s" % (e.get("hresult", ""), e.get("description") or e.get("message") or e.get("text"))
        elif not ok and "reason" in extra:
            detail = "  " + str(extra["reason"])
        print("[%s] %-4s %s%s" % (stage, "PASS" if ok else "FAIL", step, detail), flush=True)
        return ok

    def attempt(self, stage, step, fn, **extra):
        try:
            value = fn()
        except Exception as exc:  # noqa: BLE001
            self.rec(stage, step, False, error=com_err(exc), **extra)
            return None
        self.rec(stage, step, True, **extra)
        return value

    def track(self, doc, product=False):
        (self.created_products if product else self.created_docs).append(doc)
        try:
            self.created_names.append(str(doc.Name))
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ geometry
    def new_asm(self, stage):
        doc = self.attempt(stage, "Documents.Add('Product')", lambda: self.app.Documents.Add("Product"))
        if doc is not None:
            self.track(doc, product=True)
        return doc

    def add_part(self, stage, root, label):
        p = self.attempt(stage, "AddNewComponent('Part','') %s" % label,
                         lambda: root.Products.AddNewComponent("Part", ""))
        if p is None:
            return None, None
        part_doc = None
        try:
            part_doc = p.ReferenceProduct.Parent
            self.track(part_doc)
            self.log[-1].update(instance=str(p.Name), part_number=str(p.PartNumber),
                                part_document=str(part_doc.Name))
        except Exception as exc:  # noqa: BLE001
            self.rec(stage, "part document of %s" % label, False, error=com_err(exc))
        return p, part_doc

    def pad_sketch(self, stage, label, part_doc, draw, height):
        """Sketch on the part's XY plane, draw(factory), pad by height (mm)."""
        def build():
            part = part_doc.Part
            body = part.MainBody
            sketch = body.Sketches.Add(part.OriginElements.PlaneXY)
            factory = sketch.OpenEdition()
            draw(factory)
            sketch.CloseEdition()
            try:
                part.InWorkObject = body
            except Exception:  # noqa: BLE001 - MainBody is the default target anyway
                pass
            part.ShapeFactory.AddNewPad(sketch, float(height))
            part.Update()
            return body
        return self.attempt(stage, "build %s (sketch + pad %.1f mm)" % (label, height), build)

    def build_block(self, stage, root):
        p, doc = self.add_part(stage, root, "BLOCK")
        if p is None or doc is None:
            return None
        hx, hy = BLOCK["x"] / 2, BLOCK["y"] / 2

        def draw(f):
            for ax, ay, bx, by in ((-hx, -hy, hx, -hy), (hx, -hy, hx, hy),
                                   (hx, hy, -hx, hy), (-hx, hy, -hx, -hy)):
                f.CreateLine(ax, ay, bx, by)
            f.CreateClosedCircle(0.0, 0.0, BLOCK["hole_r"])
        body = self.pad_sketch(stage, "BLOCK", doc, draw, BLOCK["h"])
        if body is None:
            return None
        return {"product": p, "doc": doc, "body": body, "instance": str(p.Name)}

    def build_pin(self, stage, root):
        p, doc = self.add_part(stage, root, "PIN")
        if p is None or doc is None:
            return None
        body = self.pad_sketch(stage, "PIN", doc, lambda f: f.CreateClosedCircle(0.0, 0.0, PIN["r"]), PIN["h"])
        if body is None:
            return None
        return {"product": p, "doc": doc, "body": body, "instance": str(p.Name)}

    # ------------------------------------------------------------ faces
    def faces(self, stage, label, comp):
        """Solid faces of a part: NLS name + area + COG (part coordinates, mm)."""
        doc, body = comp["doc"], comp["body"]
        out = []
        try:
            sel = doc.Selection
            sel.Clear()
            sel.Add(body)
            used = None
            last_exc = None
            for query in FACE_SEARCH:
                try:
                    sel.Search(query)
                    used = query
                    break
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
            if used is None:
                raise last_exc  # type: ignore[misc]
            raw = int(sel.Count)
            for i in range(1, raw + 1):
                cell = sel.Item(i)
                try:
                    nls = str(cell.Value.Name)
                except Exception:  # noqa: BLE001
                    nls = ""
                head = nls.split(":", 1)[0]
                if any(m in head for m in CONSTRUCTION_MARKERS) or "Brp:(GSMPlane." in nls:
                    continue
                entry = {"index": len(out) + 1, "nls": nls}
                try:
                    info = self.app.SystemService.Evaluate(FACE_INFO_SCRIPT, 0, "face_info",
                                                           [doc, cell.Reference])
                    area_raw = float(info[0])
                    # Measurable.Area answers in m2 (measured on B32 2026-12-26: a 60x40 face
                    # = 0.0024) while GetCOG answers in mm - normalise area to mm2 here.
                    area_mm2 = area_raw * 1e6 if area_raw < 1.0 else area_raw
                    entry.update(area=area_mm2, area_raw=area_raw,
                                 cog=[float(info[1]), float(info[2]), float(info[3])],
                                 geometry_name=info[4])
                except Exception as exc:  # noqa: BLE001
                    entry["measure_error"] = com_err(exc)
                out.append(entry)
            sel.Clear()
            self.rec(stage, "faces of %s" % label, True, search=used, raw_count=raw, solid_faces=len(out),
                     faces=out)
        except Exception as exc:  # noqa: BLE001
            self.rec(stage, "faces of %s" % label, False, error=com_err(exc), faces=out)
            return None
        return out

    @staticmethod
    def pick(faces, test):
        for f in faces:
            if "area" in f and test(f):
                return f
        return None

    def classify(self, stage, block_faces, pin_faces):
        hole_full = 2 * math.pi * BLOCK["hole_r"] * BLOCK["h"]
        top_area = BLOCK["x"] * BLOCK["y"] - math.pi * BLOCK["hole_r"] ** 2
        pin_side = 2 * math.pi * PIN["r"] * PIN["h"]
        pin_end = math.pi * PIN["r"] ** 2

        def near(v, target, tol):
            return abs(v - target) <= tol

        def off_axis(f):
            return math.hypot(f["cog"][0], f["cog"][1])

        picked = {
            "block_top": self.pick(block_faces, lambda f: near(f["cog"][2], BLOCK["h"], 1e-3)
                                   and near(f["area"], top_area, 0.5)),
            # full cylinder (one face) or half cylinder (CATIA may split it in two)
            "block_hole": self.pick(block_faces, lambda f: near(f["cog"][2], BLOCK["h"] / 2, 1e-3)
                                    and off_axis(f) < BLOCK["hole_r"]
                                    and (near(f["area"], hole_full, 0.5) or near(f["area"], hole_full / 2, 0.5))),
            "pin_side": self.pick(pin_faces, lambda f: near(f["cog"][2], PIN["h"] / 2, 1e-3)
                                  and off_axis(f) < PIN["r"]
                                  and (near(f["area"], pin_side, 0.5) or near(f["area"], pin_side / 2, 0.5))),
            "pin_bottom": self.pick(pin_faces, lambda f: near(f["cog"][2], 0.0, 1e-3)
                                    and near(f["area"], pin_end, 0.5)),
        }
        missing = [k for k, v in picked.items() if v is None]
        self.rec(stage, "classify faces", not missing, missing=missing,
                 picked={k: (v["nls"] if v else None) for k, v in picked.items()},
                 expected={"block_top_area": top_area, "hole_area_full": hole_full,
                           "pin_side_area_full": pin_side, "pin_end_area": pin_end})
        return None if missing else picked

    # ------------------------------------------------------------ constraints
    def mkref(self, stage, root, path):
        return self.attempt(stage, "CreateReferenceFromName(%r)" % path[:160],
                            lambda: root.CreateReferenceFromName(path), ref_path=path)

    @staticmethod
    def count(csts):
        try:
            return int(csts.Count)
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def describe(c):
        out = {}
        for attr in ("Name", "Type", "Status", "Mode", "Orientation"):
            try:
                v = getattr(c, attr)
                out[attr] = v if isinstance(v, (int, float)) else str(v)
            except Exception as exc:  # noqa: BLE001
                out[attr] = "unreadable: %s" % com_err(exc).get("hresult", type(exc).__name__)
        return out

    def add_mono(self, stage, label, csts, code, ref):
        if ref is None:
            self.rec(stage, label, False, reason="reference missing")
            return None
        before = self.count(csts)
        try:
            c = csts.AddMonoEltCst(code, ref)
        except Exception as exc:  # noqa: BLE001
            self.rec(stage, label, False, call="AddMonoEltCst(%d)" % code, error=com_err(exc),
                     count_before=before, count_after=self.count(csts))
            return None
        self.rec(stage, label, True, call="AddMonoEltCst(%d)" % code, count_before=before,
                 count_after=self.count(csts), constraint=self.describe(c))
        return c

    def add_bi(self, stage, label, csts, code, r1, r2, dim=None):
        if r1 is None or r2 is None:
            self.rec(stage, label, False, reason="reference missing")
            return None
        before = self.count(csts)
        try:
            c = csts.AddBiEltCst(code, r1, r2)
        except Exception as exc:  # noqa: BLE001
            self.rec(stage, label, False, call="AddBiEltCst(%d)" % code, error=com_err(exc),
                     count_before=before, count_after=self.count(csts))
            return None
        extra = {}
        if dim is not None:
            try:
                c.Dimension.Value = float(dim)
                extra["dimension_value"] = float(c.Dimension.Value)
            except Exception as exc:  # noqa: BLE001
                extra["dimension_error"] = com_err(exc)
        self.rec(stage, label, True, call="AddBiEltCst(%d)" % code, count_before=before,
                 count_after=self.count(csts), constraint=self.describe(c), **extra)
        return c

    def remove(self, stage, csts, c):
        try:
            name = str(c.Name)
        except Exception:  # noqa: BLE001
            name = None
        before = self.count(csts)
        try:
            csts.Remove(name)
        except Exception as exc:  # noqa: BLE001
            self.rec(stage, "remove trial constraint %s" % name, False, error=com_err(exc))
            return
        self.rec(stage, "remove trial constraint %s" % name, True, count_before=before,
                 count_after=self.count(csts))

    # ------------------------------------------------------------ poses
    def pose(self, p):
        try:
            raw = self.app.SystemService.Evaluate(POSITION_SCRIPT, 0, "position_components", [p.Position])
            return [float(v) for v in raw]
        except Exception as exc:  # noqa: BLE001
            return {"error": com_err(exc)}

    # ------------------------------------------------------------ stages
    COAXIAL_VARIANTS = (
        ("coaxial_A", 2, True, "code 2 (On) on Axis:(face)"),
        ("coaxial_B", 2, False, "code 2 (On) on faces"),
        ("coaxial_C", 3, False, "code 3 (Concentricity) on faces"),
        ("coaxial_D", 3, True, "code 3 (Concentricity) on Axis:(face)"),
    )
    CONTACT_VARIANTS = (
        ("contact_A", 20, None, "code 20 (SurfContact) top/bottom faces"),
        ("contact_B", 2, None, "code 2 (On) top/bottom faces"),
        ("contact_C", 1, 0.0, "code 1 (Distance) = 0 top/bottom faces"),
    )

    @staticmethod
    def path(root_name, comp, nls, axis):
        target = "Axis:(%s)" % nls if axis else nls
        return "%s/%s/!%s" % (root_name, comp["instance"], target)

    def setup(self, stage):
        doc = self.new_asm(stage)
        if doc is None:
            return None
        root = doc.Product
        block = self.build_block(stage, root)
        pin = self.build_pin(stage, root)
        if block is None or pin is None:
            return None
        bf = self.faces(stage, "BLOCK", block)
        pf = self.faces(stage, "PIN", pin)
        if bf is None or pf is None:
            return None
        picked = self.classify(stage, bf, pf)
        if picked is None:
            return None
        csts = self.attempt(stage, "Connections('CATIAConstraints')", lambda: root.Connections("CATIAConstraints"))
        if csts is None:
            return None
        return {"doc": doc, "root": root, "rn": str(root.Name), "block": block, "pin": pin,
                "picked": picked, "csts": csts}

    def stage_trials(self):
        st = "TRIAL"
        s = self.setup(st)
        if s is None:
            return {}
        rn, csts, root, pk = s["rn"], s["csts"], s["root"], s["picked"]
        results = {}
        for key, code, axis, label in self.COAXIAL_VARIANTS:
            r1 = self.mkref(st, root, self.path(rn, s["block"], pk["block_hole"]["nls"], axis))
            r2 = self.mkref(st, root, self.path(rn, s["pin"], pk["pin_side"]["nls"], axis))
            c = self.add_bi(st, "%s: %s" % (key, label), csts, code, r1, r2)
            results[key] = c is not None
            if c is not None:
                results[key + "_type"] = self.describe(c).get("Type")
                self.remove(st, csts, c)
        for key, code, dim, label in self.CONTACT_VARIANTS:
            r1 = self.mkref(st, root, self.path(rn, s["block"], pk["block_top"]["nls"], False))
            r2 = self.mkref(st, root, self.path(rn, s["pin"], pk["pin_bottom"]["nls"], False))
            c = self.add_bi(st, "%s: %s" % (key, label), csts, code, r1, r2, dim=dim)
            results[key] = c is not None
            if c is not None:
                results[key + "_type"] = self.describe(c).get("Type")
                self.remove(st, csts, c)
        return results

    def stage_solve(self, trials):
        st = "SOLVE"
        coax = next((v for v in self.COAXIAL_VARIANTS if trials.get(v[0])), None)
        cont = next((v for v in self.CONTACT_VARIANTS if trials.get(v[0])), None)
        if coax is None or cont is None:
            self.rec(st, "choose conventions", False,
                     reason="no working coaxial or contact convention in TRIAL", coaxial=coax, contact=cont)
            return {}
        self.rec(st, "choose conventions", True, coaxial=coax[0], contact=cont[0])
        s = self.setup(st)
        if s is None:
            return {}
        rn, csts, root, pk, pin = s["rn"], s["csts"], s["root"], s["picked"], s["pin"]

        # misplace the pin on purpose so the solver has to move it
        a = math.radians(MISPLACE_DEG)
        comps = [1.0, 0.0, 0.0, 0.0, math.cos(a), math.sin(a), 0.0, -math.sin(a), math.cos(a), *MISPLACE_T]
        self.attempt(st, "misplace PIN (Position.SetComponents)", lambda: pin["product"].Position.SetComponents(comps))
        initial = self.pose(pin["product"])
        self.rec(st, "PIN pose before constraints", isinstance(initial, list), pose=initial)

        bi = s["block"]["instance"]
        fix = self.add_mono(st, "fix BLOCK", csts, 0, self.mkref(st, root, "%s/%s/!%s/%s/" % (rn, bi, rn, bi)))
        key, code, axis, label = coax
        c1 = self.add_bi(st, "%s: %s" % (key, label), csts, code,
                         self.mkref(st, root, self.path(rn, s["block"], pk["block_hole"]["nls"], axis)),
                         self.mkref(st, root, self.path(rn, pin, pk["pin_side"]["nls"], axis)))
        key2, code2, dim2, label2 = cont
        c2 = self.add_bi(st, "%s: %s" % (key2, label2), csts, code2,
                         self.mkref(st, root, self.path(rn, s["block"], pk["block_top"]["nls"], False)),
                         self.mkref(st, root, self.path(rn, pin, pk["pin_bottom"]["nls"], False)), dim=dim2)
        self.attempt(st, "root.Update()", lambda: root.Update())
        statuses = []
        for c in (fix, c1, c2):
            if c is not None:
                statuses.append(self.describe(c))
        self.rec(st, "constraint status after Update", True, constraints=statuses)

        final = self.pose(pin["product"])
        block_pose = self.pose(s["block"]["product"])
        verdict = {"block_pose": block_pose, "pin_pose": final}
        if isinstance(final, list):
            z_axis, origin = final[6:9], final[9:12]
            verdict["pin_z_axis"] = z_axis
            verdict["pin_origin_mm"] = origin
            verdict["moved_from_initial"] = isinstance(initial, list) and any(
                abs(x - y) > 1e-6 for x, y in zip(initial, final))
            verdict["coaxial_solved"] = abs(abs(z_axis[2]) - 1.0) < 1e-6 and math.hypot(origin[0], origin[1]) < 1e-3
            verdict["contact_solved"] = z_axis[2] > 0.999999 and abs(origin[2] - BLOCK["h"]) < 1e-3
        self.rec(st, "PIN pose after Update", isinstance(final, list), **verdict)

        # diagnostic: what a face looks like from the PRODUCT document
        diag = []
        try:
            sel = s["doc"].Selection
            sel.Clear()
            sel.Add(pin["product"])
            for query in FACE_SEARCH:
                try:
                    sel.Search(query)
                    break
                except Exception:  # noqa: BLE001
                    continue
            for i in range(1, min(int(sel.Count), 6) + 1):
                cell = sel.Item(i)
                entry = {}
                try:
                    entry["value_name"] = str(cell.Value.Name)
                except Exception as exc:  # noqa: BLE001
                    entry["value_name_error"] = com_err(exc).get("hresult")
                try:
                    entry["reference_display_name"] = str(cell.Reference.DisplayName)
                except Exception as exc:  # noqa: BLE001
                    entry["reference_display_name_error"] = com_err(exc).get("hresult")
                diag.append(entry)
            raw = int(sel.Count)
            sel.Clear()
            self.rec("DIAG", "product-context face search on PIN", True, raw_count=raw, first_items=diag)
        except Exception as exc:  # noqa: BLE001
            self.rec("DIAG", "product-context face search on PIN", False, error=com_err(exc), first_items=diag)
        return verdict

    # ------------------------------------------------------------ cleanup
    def close_created(self):
        old = None
        try:
            old = self.app.DisplayFileAlerts
            self.app.DisplayFileAlerts = False
        except Exception:  # noqa: BLE001
            pass
        # products first (that normally unloads their new parts), then any part left
        for doc in list(reversed(self.created_products)) + list(reversed(self.created_docs)):
            try:
                doc.Close()
            except Exception:  # noqa: BLE001
                pass  # already closed together with its product
        try:
            if old is not None:
                self.app.DisplayFileAlerts = old
        except Exception:  # noqa: BLE001
            pass


def env_info(app) -> dict:
    env = {"python": sys.version, "platform": platform.platform()}
    for key, getter in (("app_fullname", lambda: app.FullName), ("workbench_id", lambda: app.GetWorkbenchId())):
        try:
            env[key] = str(getter())
        except Exception as exc:  # noqa: BLE001
            env[key] = {"error": com_err(exc)}
    try:
        sc = app.SystemConfiguration
        for attr in ("Version", "Release", "ServicePack"):
            try:
                env["sys_" + attr] = getattr(sc, attr)
            except Exception as exc:  # noqa: BLE001
                env["sys_" + attr] = {"error": com_err(exc)}
    except Exception as exc:  # noqa: BLE001
        env["system_configuration"] = {"error": com_err(exc)}
    env["documents_before"] = list_docs(app)
    return env


def overall(trials: dict, solve: dict) -> str:
    coax = [k for k in ("coaxial_A", "coaxial_B", "coaxial_C", "coaxial_D") if trials.get(k)]
    cont = [k for k in ("contact_A", "contact_B", "contact_C") if trials.get(k)]
    if not trials:
        return "SETUP_FAILED: parts or face classification failed - see steps"
    if not coax or not cont:
        return "BREP_MATES_REFUSED: coaxial=%s contact=%s" % (coax or "none", cont or "none")
    if solve.get("coaxial_solved") and solve.get("contact_solved"):
        return "BREP_MATES_WORK: coaxial=%s contact=%s, solver placed the pin correctly" % (coax, cont)
    return "BREP_MATES_CREATED_NOT_SOLVED: coaxial=%s contact=%s, but the pose check failed" % (coax, cont)


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=PROBE)
    ap.add_argument("--out", default=os.path.join(here, "mechdog_asm_probe_v2_result.json"))
    ap.add_argument("--keep-open", action="store_true", help="leave the created documents open")
    args = ap.parse_args()

    try:
        import pythoncom
        import win32com.client
    except ImportError:
        print("pywin32 is missing. Install it with:  python -m pip install pywin32")
        return 2
    pythoncom.CoInitialize()

    result = {"probe": PROBE, "started": _dt.datetime.now().isoformat(timespec="seconds")}
    try:
        app = win32com.client.GetActiveObject("CATIA.Application")
    except Exception as exc:  # noqa: BLE001
        result["fatal"] = {"step": "GetActiveObject('CATIA.Application')", "error": com_err(exc),
                           "hint": "Open CATIA V5 manually first, then re-run."}
        _write(args.out, result)
        print("CATIA V5 is not running (or not reachable). Open it first.")
        return 3

    result["env"] = env_info(app)
    unsaved = [d for d in result["env"]["documents_before"] if d.get("Saved") is False]
    if unsaved:
        result["fatal"] = {"step": "pre-check", "unsaved_documents": unsaved,
                           "hint": "Save or close documents with unsaved changes, then re-run."}
        _write(args.out, result)
        print("Refusing to run: CATIA has documents with unsaved changes:", unsaved)
        return 4

    probe = Probe(app)
    trials, solve = {}, {}
    t0 = time.time()
    try:
        trials = probe.stage_trials()
        solve = probe.stage_solve(trials) if trials else {}
    except Exception as exc:  # noqa: BLE001
        result["unexpected"] = {"error": com_err(exc), "traceback": traceback.format_exc()}
    finally:
        if not args.keep_open:
            probe.close_created()
        result["documents_after"] = list_docs(app)
        before = {d.get("Name") for d in result["env"]["documents_before"]}
        after = {d.get("Name") for d in result["documents_after"]}
        result["preexisting_documents_missing_after"] = sorted(n for n in before - after if n)
        result["created_documents_still_open"] = sorted(n for n in after & set(probe.created_names))

    result["steps"] = probe.log
    result["trials"] = trials
    result["solve"] = solve
    result["elapsed_s"] = round(time.time() - t0, 2)
    result["verdict"] = overall(trials, solve)
    result["finished"] = _dt.datetime.now().isoformat(timespec="seconds")
    _write(args.out, result)
    print("\nVERDICT:", result["verdict"])
    print("Result written to:", args.out)
    return 0


def _write(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2, default=str)


if __name__ == "__main__":
    sys.exit(main())
