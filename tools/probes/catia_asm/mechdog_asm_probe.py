"""MechDog CATIA V5 assembly-constraint probe (Python / COM)  v1  2026-12-26.

Answers one question with measurements: can assembly constraints (fix,
coincidence, offset, angle) be created through CATIA V5 COM Automation on
this machine, and if so, which calling convention works?

  R1 = exact replica of what MCP_CATIA_MechDog 0.3.204 sends today
       (Product objects passed as constraint elements; codes 0 / 2).
  R2 = macro-recorder convention: Reference objects from
       Product.CreateReferenceFromName("Product1/Part1.1/!<plane name>") and
       CatConstraintType codes Reference=0, Distance=1, On=2, Angle=6.

Safety: only creates NEW product documents; never saves; never touches
documents that were already open; closes only the documents it created
(unless --keep-open). Read-only otherwise.

Usage:
    python mechdog_asm_probe.py [--out result.json] [--keep-open]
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
import traceback

POSITION_SCRIPT = (
    "Public Function position_components(p)\n"
    "    Dim a(11)\n"
    "    p.GetComponents a\n"
    "    position_components = a\n"
    "End Function\n"
)
PRODUCT_NAMES_SCRIPT = (
    "Public Function product_names(sc)\n"
    "    Dim n, a()\n"
    "    n = sc.ProductCount\n"
    "    If n < 1 Then\n"
    "        product_names = Array()\n"
    "        Exit Function\n"
    "    End If\n"
    "    ReDim a(n - 1)\n"
    "    sc.GetProductNames a\n"
    "    product_names = a\n"
    "End Function\n"
)
LICENSE_CODES = ["ASD", "MD2", "HD2", "PDG", "PD2", "MD1", "HD1", "KIN", "CPD", "DMN", "ASM", "GSD", "SMD"]


def com_err(exc: BaseException) -> dict:
    """Structured view of a pywin32 com_error (or any exception)."""
    info = {"type": type(exc).__name__, "text": str(exc)}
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


class Probe:
    def __init__(self, app):
        self.app = app
        self.log: list[dict] = []
        self.created_docs: list = []

    # ------------------------------------------------------------ recording
    def rec(self, route: str, step: str, ok: bool, **extra) -> bool:
        entry = {"route": route, "step": step, "ok": ok}
        entry.update(extra)
        self.log.append(entry)
        flag = "PASS" if ok else "FAIL"
        detail = ""
        if not ok and "error" in extra:
            e = extra["error"]
            detail = "  %s %s" % (e.get("hresult", ""), e.get("description") or e.get("message") or e.get("text"))
        print("[%s] %-4s %s%s" % (route, flag, step, detail), flush=True)
        return ok

    def attempt(self, route, step, fn, **extra):
        try:
            value = fn()
        except Exception as exc:  # noqa: BLE001
            self.rec(route, step, False, error=com_err(exc), **extra)
            return None
        self.rec(route, step, True, **extra)
        return value

    # ------------------------------------------------------------ helpers
    def new_asm(self, route):
        doc = self.attempt(route, "Documents.Add('Product')", lambda: self.app.Documents.Add("Product"))
        if doc is not None:
            self.created_docs.append(doc)
        return doc

    def add_part(self, route, root, label):
        p = self.attempt(route, "AddNewComponent('Part','') %s" % label,
                         lambda: root.Products.AddNewComponent("Part", ""))
        if p is not None:
            try:
                self.log[-1]["instance"] = str(p.Name)
                self.log[-1]["part_number"] = str(p.PartNumber)
            except Exception:  # noqa: BLE001
                pass
        return p

    @staticmethod
    def plane_name(p, which):
        part = p.ReferenceProduct.Parent.Part
        oe = part.OriginElements
        plane = {"xy": oe.PlaneXY, "yz": oe.PlaneYZ, "zx": oe.PlaneZX}[which]
        return str(plane.Name)

    def mkref(self, route, root, path):
        return self.attempt(route, "CreateReferenceFromName(%r)" % path,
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

    def try_mono(self, route, label, csts, code, elem):
        if elem is None:
            return self.rec(route, label, False, skipped="element missing")
        before = self.count(csts)
        try:
            c = csts.AddMonoEltCst(code, elem)
        except Exception as exc:  # noqa: BLE001
            return self.rec(route, label, False, call="AddMonoEltCst(%d)" % code, error=com_err(exc),
                            count_before=before, count_after=self.count(csts))
        return self.rec(route, label, True, call="AddMonoEltCst(%d)" % code,
                        count_before=before, count_after=self.count(csts), constraint=self.describe(c))

    def try_bi(self, route, label, csts, code, e1, e2, dim=None):
        if e1 is None or e2 is None:
            return self.rec(route, label, False, skipped="element missing")
        before = self.count(csts)
        try:
            c = csts.AddBiEltCst(code, e1, e2)
        except Exception as exc:  # noqa: BLE001
            return self.rec(route, label, False, call="AddBiEltCst(%d)" % code, error=com_err(exc),
                            count_before=before, count_after=self.count(csts))
        extra = {}
        if dim is not None:
            try:
                c.Dimension.Value = float(dim)
                extra["dimension_value"] = float(c.Dimension.Value)
            except Exception as exc:  # noqa: BLE001
                extra["dimension_error"] = com_err(exc)
        return self.rec(route, label, True, call="AddBiEltCst(%d)" % code, count_before=before,
                        count_after=self.count(csts), constraint=self.describe(c), **extra)

    def pose(self, p):
        try:
            raw = self.app.SystemService.Evaluate(POSITION_SCRIPT, 0, "position_components", [p.Position])
            return [float(v) for v in raw]
        except Exception as exc:  # noqa: BLE001
            return {"error": com_err(exc)}

    # ------------------------------------------------------------ routes
    def route_r1(self):
        r = "R1"
        doc = self.new_asm(r)
        if doc is None:
            return
        root = doc.Product
        p1 = self.add_part(r, root, "p1")
        p2 = self.add_part(r, root, "p2")
        if p1 is None or p2 is None:
            return
        csts = self.attempt(r, "Connections('CATIAConstraints')", lambda: root.Connections("CATIAConstraints"))
        if csts is None:
            return
        sel = doc.Selection
        try:
            sel.Clear()
            sel.Add(p1)
        except Exception:  # noqa: BLE001
            pass
        self.try_mono(r, "fix: Product object, code 0 (as MCP does)", csts, 0, p1)
        try:
            sel.Clear()
        except Exception:  # noqa: BLE001
            pass
        self.try_bi(r, "coincidence as coded in MCP: code 0, Product objects", csts, 0, p1, p2)
        self.try_bi(r, "angle as coded in MCP: code 2, Product objects", csts, 2, p1, p2)

    def route_r2(self):
        r = "R2"
        doc = self.new_asm(r)
        if doc is None:
            return {}
        root = doc.Product
        rn = str(root.Name)
        self.rec(r, "root names", True, root_name=rn, root_part_number=str(root.PartNumber))
        p1 = self.add_part(r, root, "p1")
        p2 = self.add_part(r, root, "p2")
        p3 = self.add_part(r, root, "p3")
        if p1 is None or p2 is None or p3 is None:
            return {}
        names = {}
        for label, p in (("p1", p1), ("p2", p2), ("p3", p3)):
            try:
                names[label] = {"instance": str(p.Name), "xy": self.plane_name(p, "xy"),
                                "yz": self.plane_name(p, "yz")}
            except Exception as exc:  # noqa: BLE001
                self.rec(r, "plane names %s" % label, False, error=com_err(exc))
                return {}
        self.rec(r, "plane names", True, names=names)
        csts = self.attempt(r, "Connections('CATIAConstraints')", lambda: root.Connections("CATIAConstraints"))
        if csts is None:
            return {}

        def pref(lbl, plane):
            return "%s/%s/!%s" % (rn, names[lbl]["instance"], names[lbl][plane])

        # Fix p1: recorder form first, one fallback form only if it fails.
        i1 = names["p1"]["instance"]
        fix_ok = False
        for path in ("%s/%s/!%s/%s/" % (rn, i1, rn, i1), "%s/%s/!%s/" % (rn, i1, i1)):
            ref = self.mkref(r, root, path)
            if self.try_mono(r, "fix p1 via Reference %r (code 0)" % path, csts, 0, ref):
                fix_ok = True
                break

        coin = self.try_bi(r, "coincidence p1.xy-p2.xy (code 2)", csts, 2,
                           self.mkref(r, root, pref("p1", "xy")), self.mkref(r, root, pref("p2", "xy")))
        off = self.try_bi(r, "offset p1.yz-p2.yz = 20 mm (code 1)", csts, 1,
                          self.mkref(r, root, pref("p1", "yz")), self.mkref(r, root, pref("p2", "yz")), dim=20)
        coin3 = self.try_bi(r, "coincidence p1.xy-p3.xy (code 2)", csts, 2,
                            self.mkref(r, root, pref("p1", "xy")), self.mkref(r, root, pref("p3", "xy")))
        ang = self.try_bi(r, "angle p1.yz-p3.yz = 30 deg (code 6)", csts, 6,
                          self.mkref(r, root, pref("p1", "yz")), self.mkref(r, root, pref("p3", "yz")), dim=30)
        self.rec(r, "constraint count", True, count=self.count(csts))
        self.attempt(r, "root.Update()", lambda: root.Update())

        poses = {"p1": self.pose(p1), "p2": self.pose(p2), "p3": self.pose(p3)}
        solved = {}
        p2pose, p3pose = poses["p2"], poses["p3"]
        if isinstance(p2pose, list):
            solved["p2_origin_mm"] = p2pose[9:12]
            solved["offset_solved"] = any(abs(abs(v) - 20.0) < 1e-3 for v in p2pose[9:12])
        if isinstance(p3pose, list):
            ang_deg = math.degrees(math.atan2(p3pose[1], p3pose[0]))
            solved["p3_rotation_about_z_deg"] = round(ang_deg, 6)
            solved["angle_solved"] = abs(abs(ang_deg) - 30.0) < 1e-2 or abs(abs(ang_deg) - 150.0) < 1e-2
        self.rec(r, "poses after update", True, poses=poses, solved=solved)
        return {"fix": fix_ok, "coincidence": coin, "offset": off, "coincidence_p3": coin3, "angle": ang,
                **solved}

    # ------------------------------------------------------------ cleanup
    def close_created(self):
        old = None
        try:
            old = self.app.DisplayFileAlerts
            self.app.DisplayFileAlerts = False
        except Exception:  # noqa: BLE001
            pass
        for doc in reversed(self.created_docs):
            try:
                doc.Close()
            except Exception as exc:  # noqa: BLE001
                self.rec("cleanup", "close created document", False, error=com_err(exc))
        try:
            if old is not None:
                self.app.DisplayFileAlerts = old
        except Exception:  # noqa: BLE001
            pass


def env_info(app) -> dict:
    env = {"python": sys.version, "platform": platform.platform()}
    try:
        import win32api  # noqa: F401
        import pywintypes
        env["pywin32"] = getattr(pywintypes, "__version__", "installed")
    except Exception:  # noqa: BLE001
        env["pywin32"] = "unknown"
    for key, getter in (("app_name", lambda: app.Name), ("app_fullname", lambda: app.FullName),
                        ("workbench_id", lambda: app.GetWorkbenchId())):
        try:
            env[key] = str(getter())
        except Exception as exc:  # noqa: BLE001
            env[key] = {"error": com_err(exc)}
    try:
        sc = app.SystemConfiguration
        for attr in ("Version", "Release", "ServicePack", "OperatingSystem", "ProductCount"):
            try:
                env["sys_" + attr] = getattr(sc, attr)
            except Exception as exc:  # noqa: BLE001
                env["sys_" + attr] = {"error": com_err(exc)}
        try:
            raw = app.SystemService.Evaluate(PRODUCT_NAMES_SCRIPT, 0, "product_names", [sc])
            env["product_names"] = [str(v) for v in raw]
        except Exception as exc:  # noqa: BLE001
            env["product_names"] = {"error": com_err(exc)}
        auth = {}
        for code in LICENSE_CODES:
            try:
                auth[code] = bool(sc.IsProductAuthorized(code))
            except Exception as exc:  # noqa: BLE001
                auth[code] = {"error": com_err(exc).get("hresult", "error")}
        env["is_product_authorized"] = auth
    except Exception as exc:  # noqa: BLE001
        env["system_configuration"] = {"error": com_err(exc)}
    try:
        env["documents_open_before"] = int(app.Documents.Count)
        env["documents_before"] = list_docs(app)
    except Exception:  # noqa: BLE001
        pass
    return env


def list_docs(app) -> list:
    """Name / FullName / Saved of every open document (read-only)."""
    docs = []
    try:
        for i in range(1, int(app.Documents.Count) + 1):
            d = app.Documents.Item(i)
            entry = {}
            for attr in ("Name", "FullName", "Saved"):
                try:
                    entry[attr] = getattr(d, attr) if attr == "Saved" else str(getattr(d, attr))
                except Exception:  # noqa: BLE001
                    entry[attr] = None
            docs.append(entry)
    except Exception:  # noqa: BLE001
        pass
    return docs


def verdict(log: list[dict], r2: dict) -> str:
    r1_any = any(e["ok"] for e in log if e["route"] == "R1" and e["step"].startswith(("fix", "coincidence", "angle")))
    r2_created = bool(r2) and all(r2.get(k) for k in ("fix", "coincidence", "offset", "angle"))
    r2_solved = bool(r2.get("offset_solved")) and bool(r2.get("angle_solved"))
    if r2_created and r2_solved and not r1_any:
        return "R2_WORKS_R1_FAILS: constraints work here; the MCP calling convention is the problem"
    if r2_created and r2_solved and r1_any:
        return "BOTH_WORK: constraints work here with both conventions"
    if r2_created and not r2_solved:
        return "R2_CREATED_NOT_SOLVED: constraints are created but Update did not move parts as expected"
    if not r2_created and not r1_any:
        return "ALL_ROUTES_REFUSED: this environment refuses assembly constraints via COM"
    return "MIXED: inspect steps"


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(here, "mechdog_asm_probe_result.json"))
    ap.add_argument("--keep-open", action="store_true", help="leave the created documents open")
    args = ap.parse_args()

    try:
        import pythoncom
        import win32com.client
    except ImportError:
        print("pywin32 is missing. Install it with:  python -m pip install pywin32")
        return 2
    pythoncom.CoInitialize()

    result = {"probe": "mechdog_asm_probe.py v1", "started": _dt.datetime.now().isoformat(timespec="seconds")}
    try:
        app = win32com.client.GetActiveObject("CATIA.Application")
    except Exception as exc:  # noqa: BLE001
        result["fatal"] = {"step": "GetActiveObject('CATIA.Application')", "error": com_err(exc),
                           "hint": "Open CATIA V5 manually first, then re-run."}
        _write(args.out, result)
        print("CATIA V5 is not running (or not reachable). Open it first.")
        return 3

    probe = Probe(app)
    result["env"] = env_info(app)
    unsaved = [d for d in result["env"].get("documents_before", []) if d.get("Saved") is False]
    if unsaved:
        result["fatal"] = {"step": "pre-check", "unsaved_documents": unsaved,
                           "hint": "Save or close documents with unsaved changes, then re-run."}
        _write(args.out, result)
        print("Refusing to run: CATIA has documents with unsaved changes:", unsaved)
        return 4
    r2 = {}
    try:
        probe.route_r1()
        r2 = probe.route_r2() or {}
    except Exception as exc:  # noqa: BLE001
        result["unexpected"] = {"error": com_err(exc), "traceback": traceback.format_exc()}
    finally:
        if not args.keep_open:
            probe.close_created()
        try:
            result["documents_open_after"] = int(app.Documents.Count)
            result["documents_after"] = list_docs(app)
        except Exception:  # noqa: BLE001
            pass

    result["steps"] = probe.log
    result["r2_summary"] = r2
    result["verdict"] = verdict(probe.log, r2)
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
