# -*- coding: utf-8 -*-
"""修复版轻量 PDB 几何解析与 ribbon/pocket 构建（MN 不可用时兜底，亦用于 hybrid 口袋细棍）。

v0.4 修复点：
- 按 `(chain, resi)` 粒度过滤 `altloc`（默认保留最高占据率，不误删独占单构象残基如 TTG）；
- 仅读取首个 `MODEL`（遇到第二个 `MODEL` 或首个 `ENDMDL` 后停止）；
- 解析 `HELIX` / `SHEET` 记录，仅在无记录时回退 Ramachandran 判定；
- 解析 `CONECT` 记录供配体精确连键；
- 全程兼容插入码 `icode`；
- 复用 `ligand_geom` 的 `VDW` / `CPK` / `_parse_sdf` / `_bond_tube`（零重复代码）。
"""
from __future__ import annotations

from pathlib import Path

from .ligand_geom import _LIGAND_GEOM
from .studio import _STUDIO

_PDB_GEOM = r"""
WATER = {"HOH", "WAT", "DOD", "H2O"}
IONS = {"NA", "CL", "K", "MG", "ZN", "CA", "MN", "FE", "CU", "NI", "CO",
        "SO4", "PO4", "GOL", "EDO", "PEG", "PG4"}
NA_RES = {"DA", "DC", "DG", "DT", "DU", "A", "C", "G", "U", "RA", "RC", "RG", "RU"}


def _resi_key(s, icode=""):
    s = str(s).strip()
    try:
        return (int(s), str(icode or "").strip())
    except ValueError:
        num = ""
        rest = ""
        for ch in s:
            if (ch.isdigit() or (ch == "-" and not num)) and not rest:
                num += ch
            else:
                rest += ch
        return (int(num) if num else 0, rest + str(icode or "").strip())


def _parse_pdb(path, altloc_policy="per_residue_primary"):
    raw_atoms = []
    ss_ranges = []  # ("H"|"E", chain, start_key, end_key)
    conect = []
    in_model = False
    model_done = False

    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            rec = line[:6]
            if rec == "MODEL ":
                if model_done:
                    break
                in_model = True
                continue
            if rec == "ENDMDL":
                if in_model:
                    model_done = True
                    break
                continue
            if rec == "HELIX " and len(line) >= 38:
                ch = line[19].strip()
                try:
                    s_rk = _resi_key(line[21:25], line[25])
                    e_rk = _resi_key(line[33:37], line[37])
                    ss_ranges.append(("H", ch, s_rk, e_rk))
                except Exception:
                    pass
                continue
            if rec == "SHEET " and len(line) >= 38:
                ch = line[21].strip()
                try:
                    s_rk = _resi_key(line[22:26], line[26])
                    e_rk = _resi_key(line[33:37], line[37])
                    ss_ranges.append(("E", ch, s_rk, e_rk))
                except Exception:
                    pass
                continue
            if rec == "CONECT":
                nums = [int(line[i:i + 5]) for i in range(6, len(line.rstrip()), 5) if line[i:i + 5].strip()]
                if len(nums) >= 2:
                    conect.append(nums)
                continue
            if rec in ("ATOM  ", "HETATM") and len(line) >= 54:
                try:
                    serial = int(line[6:11])
                except ValueError:
                    serial = len(raw_atoms) + 1
                name = line[12:16].strip()
                alt = line[16:17].strip()
                resn = line[17:20].strip()
                chain = line[21].strip()
                resi = line[22:26].strip()
                icode = line[26:27].strip()
                elem = line[76:78].strip() if len(line) >= 78 else ""
                if not elem:
                    two = {"CL", "BR", "NA", "MG", "ZN", "FE", "CA", "MN", "CO", "NI", "CU"}
                    cand = line[12:14].strip().upper()
                    elem = cand if cand in two else ("".join(c for c in name if c.isalpha())[:1] or resn[:1])
                try:
                    xyz = (float(line[30:38]), float(line[38:46]), float(line[46:54]))
                    occ = float(line[54:60]) if len(line) >= 60 and line[54:60].strip() else 1.0
                    bfac = float(line[60:66]) if len(line) >= 66 and line[60:66].strip() else 0.0
                except ValueError:
                    continue
                raw_atoms.append({
                    "serial": serial, "name": name, "alt": alt, "resn": resn,
                    "chain": chain, "resi": resi, "icode": icode,
                    "elem": elem.upper(), "xyz": Vector(xyz),
                    "occ": occ, "het": rec == "HETATM", "bfac": bfac,
                })

    # 按残基粒度过滤 altloc
    if altloc_policy == "per_residue_primary":
        by_cr = {}
        for a in raw_atoms:
            by_cr.setdefault((a["chain"], a["resi"], a["icode"]), {}).setdefault(a["alt"], []).append(a)
        atoms = []
        for cr, grp in by_cr.items():
            non_empty = sorted(k for k in grp if k)
            if len(non_empty) <= 1:
                for lst in grp.values():
                    atoms.extend(lst)
            else:
                def _sc(letter):
                    qs = [x["occ"] for x in grp[letter]]
                    return (-sum(qs) / max(1, len(qs)), letter)
                best = min(non_empty, key=_sc)
                atoms.extend(grp.get("", []))
                atoms.extend(grp[best])
    else:
        atoms = raw_atoms

    for idx, a in enumerate(atoms):
        a["idx"] = idx
    return atoms, ss_ranges, conect


def _key(a):
    return (a["chain"], a["resi"], a["icode"])


def _conect_pairs(atoms, conect):
    s2i = {a["serial"]: a["idx"] for a in atoms}
    seen = set()
    pairs = []
    for nums in conect:
        a = s2i.get(nums[0])
        if a is None:
            continue
        for sn in nums[1:]:
            b = s2i.get(sn)
            if b is None or a == b:
                continue
            k = (min(a, b), max(a, b))
            if k not in seen:
                seen.add(k)
                pairs.append(k)
    return pairs


def _bond_pairs(atoms, cutoff=1.9, ligand_only=False, conect=None):
    sel = list(range(len(atoms)))
    if ligand_only:
        sel = [i for i in sel if atoms[i]["het"] and atoms[i]["resn"] not in WATER]
    sel_set = set(sel)

    pairs = []
    seen = set()
    if conect:
        for i, j in _conect_pairs(atoms, conect):
            if i in sel_set and j in sel_set and (i, j) not in seen:
                seen.add((i, j))
                pairs.append((i, j))

    cell = cutoff
    grid = {}
    for i in sel:
        p = atoms[i]["xyz"]
        k = (int(p.x // cell), int(p.y // cell), int(p.z // cell))
        grid.setdefault(k, []).append(i)

    offs = [(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)]
    for i in sel:
        a = atoms[i]
        if a["resn"] in WATER:
            continue
        p = a["xyz"]
        base = (int(p.x // cell), int(p.y // cell), int(p.z // cell))
        for dx, dy, dz in offs:
            for j in grid.get((base[0] + dx, base[1] + dy, base[2] + dz), ()):
                if j <= i or (i, j) in seen:
                    continue
                b = atoms[j]
                if b["resn"] in WATER:
                    continue
                same = _key(a) == _key(b)
                adj = False
                if a["chain"] == b["chain"] and not a["het"] and not b["het"]:
                    try:
                        adj = abs(int(a["resi"]) - int(b["resi"])) == 1
                    except (ValueError, TypeError):
                        adj = False
                ok = same or (adj and (
                    (a["name"] == "C" and b["name"] == "N") or
                    (a["name"] == "N" and b["name"] == "C") or
                    (a["name"] in ("O3'", "O3*") and b["name"] == "P") or
                    (a["name"] == "P" and b["name"] in ("O3'", "O3*"))))
                if not ok:
                    continue
                d = (a["xyz"] - b["xyz"]).length
                if 0.4 <= d <= cutoff:
                    seen.add((i, j))
                    pairs.append((i, j))
    return pairs


def _make_atoms_grouped(atoms, scale=1.0, subdiv=3, only_het=False,
                        ligand=True, exclude_water=True, mask=None, lig_resn=None,
                        lig_carbon_only=True):
    groups = {}
    counts = {}
    for a in atoms:
        if exclude_water and a["resn"] in WATER:
            continue
        if only_het and not a["het"]:
            continue
        if mask is not None and not mask(a):
            continue
        is_lig = a["het"] and a["resn"] not in IONS
        if lig_resn is not None and a["resn"] not in lig_resn:
            is_lig = False
        if ligand and is_lig and (not lig_carbon_only or a["elem"] == "C"):
            ek = "lig"
        else:
            ek = a["elem"]
        if ek not in groups:
            groups[ek] = bmesh.new()
            counts[ek] = 0
        r = VDW.get(a["elem"], 0.16) * scale
        m = bmesh.ops.create_icosphere(groups[ek], subdivisions=subdiv, radius=r)
        bmesh.ops.translate(groups[ek], verts=m["verts"], vec=a["xyz"])
        counts[ek] += 1
    return groups, counts


def _make_bonds(atoms, pairs, radius=0.055, seg=8):
    bm = bmesh.new()
    for i, j in pairs:
        _bond_tube(bm, atoms[i]["xyz"], atoms[j]["xyz"], radius, seg=seg, n_bond=1)
    return bm


def _tube_poly(bm, pts, radius, seg=6):
    rings = []
    for i, p in enumerate(pts):
        d = (pts[1] - pts[0]) if i == 0 else ((pts[-1] - pts[-2]) if i == len(pts) - 1 else (pts[i + 1] - pts[i - 1]))
        if d.length < 1e-9:
            continue
        d.normalize()
        ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
        a = d.cross(ref).normalized()
        b = d.cross(a).normalized()
        rings.append([bm.verts.new(p + a * (math.cos(2 * math.pi * k / seg) * radius)
                                     + b * (math.sin(2 * math.pi * k / seg) * radius))
                      for k in range(seg)])
    for i in range(len(rings) - 1):
        r1, r2 = rings[i], rings[i + 1]
        for k in range(seg):
            k2 = (k + 1) % seg
            try:
                bm.faces.new((r1[k], r1[k2], r2[k2], r2[k]))
            except ValueError:
                pass


def _na_ribbon(atoms, radius=0.065):
    groups = {}
    for a in atoms:
        if a["het"] or a["resn"] not in NA_RES:
            continue
        if a["name"] not in ("P", "C1'", "C1*"):
            continue
        groups.setdefault((a["chain"], a["name"]), []).append(a)
    bm = bmesh.new()
    strands = 0
    for _, arr in groups.items():
        arr.sort(key=lambda x: _resi_key(x["resi"], x["icode"]))
        if len(arr) < 2:
            continue
        _tube_poly(bm, [a["xyz"] for a in arr], radius, seg=6)
        strands += 1
    if strands == 0:
        bm.free()
        return None, 0
    return bm, strands


def _dihedral(p0, p1, p2, p3):
    b0, b1, b2 = p0 - p1, p2 - p1, p3 - p2
    if b1.length < 1e-9 or b2.length < 1e-9:
        return None
    b1n = b1.normalized()
    v = b0 - b0.dot(b1n) * b1n
    w = b2 - b2.dot(b1n) * b1n
    if v.length < 1e-9 or w.length < 1e-9:
        return None
    return math.degrees(math.atan2(b1n.cross(v).dot(w), v.dot(w)))


def _ss_from_phipsi(phi, psi):
    if phi is None or psi is None:
        return "C"
    if -110.0 < phi < -35.0 and -75.0 < psi < -5.0:
        return "H"
    if -175.0 < phi < -70.0 and 95.0 < psi < 180.0:
        return "E"
    if 30.0 < phi < 90.0 and 5.0 < psi < 70.0:
        return "P"
    return "C"


def _residue_chain(atoms):
    order, resid = [], {}
    for a in atoms:
        if a["het"]:
            continue
        k = _key(a)
        if k not in resid:
            resid[k] = {"chain": a["chain"], "resi": a["resi"], "icode": a["icode"], "atoms": {}}
            order.append(k)
        resid[k]["atoms"][a["name"]] = a
    out = [resid[k] for k in order if all(n in resid[k]["atoms"] for n in ("CA", "N", "C"))]
    for i, r in enumerate(out):
        r["break"] = (i == 0)
        if i:
            p = out[i - 1]
            if p["chain"] != r["chain"]:
                r["break"] = True
            else:
                try:
                    d_ca = (r["atoms"]["CA"]["xyz"] - p["atoms"]["CA"]["xyz"]).length
                    r["break"] = d_ca > 0.45  # nm (4.5 Å)，天然兼容插入码
                except Exception:
                    r["break"] = True
    return out


def _ss_assign(res, ss_ranges=None):
    if ss_ranges:
        ss_map = {}
        for kind, ch, s_rk, e_rk in ss_ranges:
            ss_map.setdefault(ch, []).append((kind, s_rk, e_rk))
        for r in res:
            rk = _resi_key(r["resi"], r["icode"])
            hit = "C"
            for kind, s_rk, e_rk in ss_map.get(r["chain"], ()):
                if s_rk <= rk <= e_rk:
                    hit = kind
                    break
            r["ss"] = hit
        return res
    # 回退 Ramachandran 判定
    for i, r in enumerate(res):
        a = r["atoms"]
        phi = None
        if i and not r["break"] and "C" in res[i - 1]["atoms"]:
            phi = _dihedral(res[i - 1]["atoms"]["C"]["xyz"], a["N"]["xyz"], a["CA"]["xyz"], a["C"]["xyz"])
        psi = None
        if i + 1 < len(res) and not res[i + 1]["break"] and "N" in res[i + 1]["atoms"]:
            psi = _dihedral(a["N"]["xyz"], a["CA"]["xyz"], a["C"]["xyz"], res[i + 1]["atoms"]["N"]["xyz"])
        r["ss"] = _ss_from_phipsi(phi, psi)
    return res


def _ribbon(res, w_h=0.22, w_e=0.19, w_c=0.10, th_h=0.045, th_e=0.040, th_c=0.10, ring=12, sub=5):
    if not res:
        return None, 0
    import numpy as _np
    pts = []
    for i, r in enumerate(res):
        a = r["atoms"]
        ca = a["CA"]["xyz"]
        cb = a.get("CB")
        if cb is not None:
            ref = cb["xyz"] - ca
        else:
            prev = res[i - 1]["atoms"]["CA"]["xyz"] if i and not r["break"] else ca
            nxt = res[i + 1]["atoms"]["CA"]["xyz"] if i + 1 < len(res) and not res[i + 1]["break"] else ca
            ref = Vector((0, 0, 1)).cross(nxt - prev) if (nxt - prev).length > 1e-6 else Vector((0, 1, 0))
        pts.append({"p": ca.copy(), "ref": ref.normalized() if ref.length > 1e-6 else Vector((0, 1, 0)),
                    "ss": r["ss"], "brk": r["break"]})
    n = len(pts)
    for i, f in enumerate(pts):
        p0 = pts[max(0, i - 1)]["p"] if not f["brk"] else f["p"]
        p1 = pts[min(n - 1, i + 1)]["p"]
        t = p1 - p0
        f["t"] = t.normalized() if t.length > 1e-9 else Vector((1, 0, 0))
        nv = f["ref"] - f["ref"].dot(f["t"]) * f["t"]
        f["nrm"] = nv.normalized() if nv.length > 1e-6 else Vector((0, 0, 1))

    segs = []
    cur = [0]
    for i in range(1, n):
        if pts[i]["brk"] or pts[i]["ss"] != pts[i - 1]["ss"]:
            segs.append(cur)
            cur = [i]
        else:
            cur.append(i)
    segs.append(cur)
    for seg in segs:
        ss0 = pts[seg[0]]["ss"]
        if ss0 not in ("H", "E") or len(seg) < 3:
            continue
        P = _np.array([[pts[i]["p"].x, pts[i]["p"].y, pts[i]["p"].z] for i in seg])
        c0 = P.mean(axis=0)
        _, _V = _np.linalg.eigh((P - c0).T @ (P - c0))
        if ss0 == "E":
            nr = Vector(_V[:, 0].tolist()).normalized()
            for i in seg:
                pts[i]["nrm"] = nr.copy()
        else:
            A = Vector(_V[:, 2].tolist()).normalized()
            cv = Vector(c0.tolist())
            for i in seg:
                v0 = pts[i]["p"] - cv
                rad = v0 - v0.dot(A) * A
                if rad.length > 1e-5:
                    pts[i]["nrm"] = rad.normalized()

    def cr(p0, p1, p2, p3, t):
        t2 = t * t
        t3 = t2 * t
        return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)

    blocks = []
    cur = [0]
    for i in range(1, n):
        if pts[i]["brk"]:
            blocks.append(cur)
            cur = [i]
        else:
            cur.append(i)
    blocks.append(cur)

    WT = {"H": (w_h, th_h), "E": (w_e, th_e), "P": (w_c, th_c), "C": (w_c, th_c)}
    bm = bmesh.new()
    total = 0
    for block in blocks:
        m = len(block)
        if m < 2:
            continue
        samples = []
        for k in range(m - 1):
            i1, i2 = block[k], block[k + 1]
            p0 = pts[block[k - 1]]["p"] if k > 0 else pts[i1]["p"]
            p1, p2 = pts[i1]["p"], pts[i2]["p"]
            p3 = pts[block[k + 2]]["p"] if k + 2 < m else pts[i2]["p"]
            w1, h1 = WT.get(pts[i1]["ss"], WT["C"])
            w2, h2 = WT.get(pts[i2]["ss"], WT["C"])
            for s in range(sub):
                u = s / float(sub)
                pos = cr(p0, p1, p2, p3, u)
                nn = pts[i1]["nrm"] * (1 - u) + pts[i2]["nrm"] * u
                tv = (pts[i1]["t"] * (1 - u) + pts[i2]["t"] * u).normalized()
                nn = nn - nn.dot(tv) * tv
                nn = nn.normalized() if nn.length > 1e-6 else Vector((0, 0, 1))
                samples.append((pos, nn, tv.cross(nn).normalized(), w1 * (1 - u) + w2 * u, h1 * (1 - u) + h2 * u))
        prev_ring = None
        for pos, nn, bb, w, th in samples:
            cur_ring = [bm.verts.new(pos + bb * (math.cos(2 * math.pi * r / ring) * w / 2)
                                     + nn * (math.sin(2 * math.pi * r / ring) * th / 2))
                        for r in range(ring)]
            total += ring
            if prev_ring is not None:
                for r in range(ring):
                    r2 = (r + 1) % ring
                    try:
                        bm.faces.new((prev_ring[r], prev_ring[r2], cur_ring[r2], cur_ring[r]))
                    except ValueError:
                        pass
            prev_ring = cur_ring
    return bm, total


def _pocket_surface(atoms, ligand_xyz, radius=0.95, voxel=0.085, smooth_iter=24,
                    color=(0.93, 0.96, 1.0), alpha=0.16, mat_name="m_surf"):
    if not ligand_xyz:
        return None, 0
    sel = [a for a in atoms if not a["het"] and a["resn"] not in WATER
           and any((a["xyz"] - p).length < radius for p in ligand_xyz)]
    if len(sel) < 10:
        return None, 0
    bm = bmesh.new()
    for a in sel:
        m = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=VDW.get(a["elem"], 0.16) * 1.02)
        bmesh.ops.translate(bm, verts=m["verts"], vec=a["xyz"])
    ob = _obj_from_bm("PocketSurface", bm, _mat(mat_name, color, rough=0.30, alpha=alpha))
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    mod = ob.modifiers.new("Remesh", 'REMESH')
    mod.mode = 'VOXEL'
    mod.voxel_size = voxel
    mod.use_smooth_shade = True
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
        sm = ob.modifiers.new("Smooth", 'SMOOTH')
        sm.factor = 0.85
        sm.iterations = smooth_iter
        bpy.ops.object.modifier_apply(modifier=sm.name)
    except Exception as e:
        _MV["surface_warning"] = str(e)[:200]
    _smooth(ob)
    return ob, len(sel)
"""


def molecule_code(pdb_path: str, style: str = "ball_and_stick",
                  center: bool = True, scale: float = 1.0,
                  atom_subdiv: int = 3, bond_radius: float = 0.0055,
                  ribbon_width: float = 0.22, ribbon_thickness: float = 0.045,
                  ribbon_color=(0.54, 0.70, 0.83),
                  ligand_color=(0.91, 0.57, 0.23),
                  ligand_resn: str | None = None,
                  ligand_sdf: str | None = None,
                  pocket_resn: int = 8,
                  pocket_cutoff_nm: float = 0.45,
                  pocket_surface: bool = False,
                  altloc_policy: str = "per_residue_primary") -> str:
    """修复版 PDB 几何代码（支持 `ligand_sdf` 精确驱动口袋与 CPK 杂原子色）。"""
    return f"""
{_STUDIO}
{_LIGAND_GEOM}
{_PDB_GEOM}
_clear_scene()
atoms, ss_ranges, conect = _parse_pdb({str(Path(pdb_path).as_posix())!r}, altloc_policy={altloc_policy!r})
if not atoms:
    raise RuntimeError("PDB 里没有 ATOM/HETATM")

xs = [a["xyz"].x for a in atoms]; ys = [a["xyz"].y for a in atoms]; zs = [a["xyz"].z for a in atoms]
_OFF = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)) if {bool(center)} else Vector((0, 0, 0))
extent = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)) / 10.0
for a in atoms:
    a["xyz"] = (a["xyz"] - _OFF) * 0.1

mats = {{k: _mat("m_" + str(k), v, rough=0.38) for k, v in CPK.items()}}
mats["lig"] = _mat("m_lig", {tuple(ligand_color)!r}, rough=0.26)
mats["ribbon"] = _mat("m_ribbon", {tuple(ribbon_color)!r}, rough=0.42)
mats["bond"] = _mat("m_bond", (0.76, 0.78, 0.80), rough=0.42)

style = {style!r}
SUBDIV = {int(atom_subdiv)}
BOND_R = {float(bond_radius)}
_MV["ss_source"] = "pdb_header" if ss_ranges else "ramachandran"

if style in ("cartoon", "hybrid"):
    res = _ss_assign(_residue_chain(atoms), ss_ranges=ss_ranges or None)
    bm_r, nv = _ribbon(res, w_h={float(ribbon_width)}, w_e={float(ribbon_width) * 0.86},
                       th_h={float(ribbon_thickness)}, th_e={float(ribbon_thickness) * 0.85})
    if bm_r is None:
        raise RuntimeError("没有可用主链残基，无法生成 ribbon")
    _smooth(_obj_from_bm("Ribbon", bm_r, mats["ribbon"]))
    bm_na, nstr = _na_ribbon(atoms, radius=0.065)
    if bm_na is not None:
        _smooth(_obj_from_bm("NucleicAcid", bm_na, _mat("m_na", (0.56, 0.44, 0.80), rough=0.42)))
        _MV["na_strands"] = nstr
    from collections import Counter
    _MV["ss"] = dict(Counter(r["ss"] for r in res))
    _MV["ribbon_verts"] = nv
    _MV["residues"] = len(res)
    _MV["style"] = style

    if style == "hybrid":
        _LR = set(x.strip() for x in {ligand_resn!r}.replace("'", "").split(",") if x.strip()) if {ligand_resn!r} else None
        _LIGSDF = {ligand_sdf!r}
        lig_xyz = []
        if _LIGSDF:
            _la, _nb, _lc = _build_sdf_ligand(
                _LIGSDF, offset_angstrom=_OFF, scale={float(scale)}, bond_r=BOND_R * 2.2,
                subdiv=max(SUBDIV, 3), carbon_color={tuple(ligand_color)!r},
            )
            lig_xyz = [a["xyz"] for a in _la]
            _MV["ligand_atoms"] = len(_la)
            _MV["ligand_bonds"] = _nb
            _MV["ligand_source"] = "sdf"
            _MV["ligand_center"] = [round(_lc.x, 3), round(_lc.y, 3), round(_lc.z, 3)]
        else:
            lig_atoms = [a for a in atoms if a["het"] and a["resn"] not in WATER
                         and a["resn"] not in IONS and (_LR is None or a["resn"] in _LR)]
            if lig_atoms:
                lig_xyz = [a["xyz"] for a in lig_atoms]
                lg, _ = _make_atoms_grouped(atoms, scale={float(scale)}, subdiv=max(SUBDIV, 3),
                                            only_het=True, ligand=True, lig_resn=_LR, lig_carbon_only=True)
                for k, bm in lg.items():
                    _smooth(_obj_from_bm("Lig_" + k, bm, mats.get(k, mats["DEFAULT"])))
                pairs = [(i, j) for i, j in _bond_pairs(atoms, ligand_only=True, conect=conect)
                         if (_LR is None or (atoms[i]["resn"] in _LR and atoms[j]["resn"] in _LR))]
                _smooth(_obj_from_bm("LigBonds", _make_bonds(atoms, pairs, radius=BOND_R * 1.4), mats["bond"]))
                _MV["ligand_atoms"] = len(lig_atoms)
                _MV["ligand_bonds"] = len(pairs)
                lc = Vector((0, 0, 0))
                for p in lig_xyz:
                    lc += p
                lc /= len(lig_xyz)
                _MV["ligand_center"] = [round(lc.x, 3), round(lc.y, 3), round(lc.z, 3)]

        # 口袋残基：严格围绕当前配体坐标（SDF 优先）筛选
        pocket_keys = set()
        if lig_xyz:
            pdist = {{}}
            for a in atoms:
                if a["het"] or a["resn"] in WATER:
                    continue
                best = min((a["xyz"] - p).length for p in lig_xyz)
                if best < {float(pocket_cutoff_nm)}:
                    k = _key(a)
                    if k not in pdist or best < pdist[k]:
                        pdist[k] = best
            pocket_keys = set(sorted(pdist, key=lambda k: pdist[k])[:{int(pocket_resn)}])
            if {bool(pocket_surface)}:
                so, ns = _pocket_surface(atoms, lig_xyz)
                if so is not None:
                    _MV["surface_atoms"] = ns
                    _MV["surface_verts"] = len(so.data.vertices)
        if pocket_keys:
            pg, _ = _make_atoms_grouped(atoms, scale=0.17, subdiv=2, mask=lambda a: _key(a) in pocket_keys)
            for k, bm in pg.items():
                _smooth(_obj_from_bm("Pocket_" + k, bm, mats.get(k, mats["DEFAULT"])))
            ppairs = _bond_pairs(atoms, ligand_only=False, conect=conect)
            pp = [(i, j) for i, j in ppairs if _key(atoms[i]) in pocket_keys and _key(atoms[j]) in pocket_keys]
            _smooth(_obj_from_bm("PocketBonds", _make_bonds(atoms, pp, radius=BOND_R), mats["bond"]))
            _MV["pocket_residues"] = len(pocket_keys)
else:
    only_het = style == "ligand_only"
    groups, counts = _make_atoms_grouped(atoms, scale={float(scale)}, subdiv=SUBDIV,
                                         only_het=only_het, ligand=True, lig_carbon_only=True)
    for k, bm in groups.items():
        _smooth(_obj_from_bm("Atoms_" + str(k), bm, mats.get(k, mats["DEFAULT"])))
    _MV["elements"] = counts
    _MV["atoms"] = sum(counts.values())
    if style in ("ball_and_stick", "ligand_only"):
        pairs = _bond_pairs(atoms, ligand_only=only_het, conect=conect)
        _smooth(_obj_from_bm("Bonds", _make_bonds(atoms, pairs, radius=BOND_R), mats["bond"]))
        _MV["bonds"] = len(pairs)
    _MV["style"] = style

_MV["extent_nm"] = round(extent, 2)
"""
