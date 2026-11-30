"""
Independent first-principles check of the engine's results.

    python tools/independent_check.py            # prints a table; exit code 1 on any unexpected difference

A separate implementation (no code shared with the solver or the tool) of AISC Design Guide 11's walking
procedure and the basic AISC 360 strength quantities. It reads member properties straight from the AISC shape table
in engine/paper and takes from the engine only the layout it chose (spans, spacing, members, slab, loads from the
occupancy table). Everything else is recomputed and compared with the captured values:

  DG 11 (Ch. 4):  E_c, n, transformed I of the infill and girder panels, w_j, w_g, Δ_j, Δ_g, D_s, D_j, D_g, B_j, B_g,
                  W_j (×1.5 continuous infills), W_g, f_n, Δ'_g (L_g < B_j), W, a_p/g = 65 e^(−0.35 f_n) / (β W)
  Carbon:         steel, deck, stud and concrete take-off of the bay and EC = Σ mass × factor (kg CO2e), per ft²
  AISC 360:       infill factored loads and V_u, M_u (1.4D and 1.2D + 1.6L), steel weight of the bay, the plastic
                  moment φM_p of the bare infill, the composite φM_n of the infill by the plastic stress distribution
                  (I3.2a, with C_c at the stress-block centroid), and the shear strength φV_n (G2.1, φ_v = 1.0 only
                  where h/t_w ≤ 2.24 √(E/F_y))

Known, explained differences (the paper's code, shown faithfully by the tool) are reported as notes, not failures:
the composite lever arm when the PNA is in the web (h_r + t_c/2 instead of h_r + t_c − a/2), added topping counted
as weight but not as strength, and φ_v = 1.0 for the slender-web shapes of the study's table. Table 3-2 values (φM_p,
φV_n) are accepted within their whole-unit rounding.
"""
import math
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import pandas as pd  # noqa: E402

from server import engine as eng  # noqa: E402

SHAPES = pd.read_csv(os.path.join(REPO, 'engine', 'paper', 'AISC STEEL MANUAL V16 (Modified) Sorted.csv'), encoding='latin1')
SHAPES = SHAPES[SHAPES['Type'] == 'W'].set_index('AISC_Manual_Label')
# The study reads I_x and Z_x from the Manual's Table 3-2 columns (three significant figures), not Table 1-1's 'Ix'/'Zx'.
SHAPES['Ix'], SHAPES['Zx'] = SHAPES['Ix [in4]'].astype(float), SHAPES['Zx [in3]'].astype(float)

BASE = dict(girder_span=30, infill_span=30, conc_type=0, deck_type=3, clear_spans=3, building_use=3,
            percent_comp=50, floor_length=200, floor_width=200)
CASES = [
    ('composite', {}), ('composite', dict(girder_span=50, infill_span=30)), ('composite', dict(girder_span=30, infill_span=45)),
    ('composite', dict(conc_type=1, deck_type=2, percent_comp=75, girder_span=25, infill_span=35)),
    ('composite', dict(deck_type=1.5, girder_span=24, infill_span=24)), ('composite', dict(girder_span=12, infill_span=18)),
    ('noncomposite', dict(girder_span=40, infill_span=40)), ('noncomposite', {}),
    ('noncomposite', dict(conc_type=1, deck_type=2, girder_span=25, infill_span=35)),
]


def one(x):
    return x[0] if isinstance(x, list) and len(x) == 1 else x


def dg11(v, inf, gir):
    """DG 11 walking, Chapter 4, from the shape table and the bay's layout."""
    Lj, Lg, s = v['Infill_Span'], v['Girder_Span'], v['infill_spacing']
    hr, tc = v['Deck_Type'], v['selected_deck_topping_thickness'] + (v.get('Additional_Topping') or 0)
    Es, fc, wc = v['Es'], v['f_prime_c'], v['conc_density']
    Ec = wc ** 1.5 * math.sqrt(fc)                       # ksi
    n = Es / (1.35 * Ec)                                 # dynamic modular ratio
    # infill panel: slab above the ribs, effective width min(0.4 L_j, s)
    b = min(0.4 * Lj, s) * 12 / n
    Ac, y_c = b * tc, inf['d'] / 2 + hr + tc / 2      # from the steel centroid
    yb = Ac * y_c / (Ac + inf['A'])
    Ij = b * tc ** 3 / 12 + Ac * (y_c - yb) ** 2 + inf['Ix'] + inf['A'] * yb ** 2
    wj = s * (v['live_load_vibrations'] + v['Final_Slab_SW'] + v['dead_load']) + inf['W']           # plf
    dj = 5 * wj * Lj ** 4 * 1728 / (384 * Es * 1000 * Ij)
    de = tc + hr / 2
    Ds = 12 * de ** 3 / (12 * n)
    Dj = Ij / s
    Bj = 2.0 * (Ds / Dj) ** 0.25 * Lj
    Wj = 1.5 * (wj / s) * Bj * Lj
    # girder panel: deck ribs parallel, rib concrete at half width; effective width 2 min(0.2 L_g, 0.5 L_j)
    bg = 2 * min(0.2 * Lg, 0.5 * Lj) * 12 / n
    A1, y1 = bg * tc, gir['d'] / 2 + hr + tc / 2
    A2, y2 = bg / 2 * hr, gir['d'] / 2 + hr / 2
    ygb = (A1 * y1 + A2 * y2) / (A1 + A2 + gir['A'])
    Ig = bg * tc ** 3 / 12 + A1 * (y1 - ygb) ** 2 + bg / 2 * hr ** 3 / 12 + A2 * (y2 - ygb) ** 2 + gir['Ix'] + gir['A'] * ygb ** 2
    wg = Lj * (wj / s) + gir['W']
    dg = 5 * wg * Lg ** 4 * 1728 / (384 * 29e6 * Ig)
    Dg = Ig / Lj
    Bg = 1.8 * (Dj / Dg) ** 0.25 * Lg
    Wg = (wg / Lj) * Bg * Lg
    fn = 0.18 * math.sqrt(386 / (dj + dg))
    dgr = max(Lg / Bj * dg, 0.5 * dg) if Lg < Bj else dg
    W = dj / (dj + dgr) * Wj + dgr / (dj + dgr) * Wg
    beta = v.get('damping_ratio', v.get('DR'))
    ap = 65 * math.exp(-0.35 * fn) / (beta * W) * 100
    return dict(Ec=Ec, n=n, Ij=Ij, wj=wj, DEF_j=dj, Ds=Ds, Dj=Dj, Bj=Bj, Wj=Wj, Ig=Ig, wg=wg, DEF_g=dg, Dg=Dg, Bg=Bg, Wg=Wg,
                fn=fn, DEF_g_reduced=dgr, W=W, peak_acceleration=ap)


def strength(v, inf, gir, composite):
    """Infill demands and capacities (AISC 360), from the shape table."""
    Lj, s, N, Lg = v['Infill_Span'], v['infill_spacing'], v['NumInfill'], v['Girder_Span']
    Fy, Es = v['Fy'], v['Es']
    trib = Lg / (N + 1)
    DL = v['SDL'] + v['Final_Slab_SW'] + inf['W'] / trib        # psf, with the beam's own weight spread over its strip
    wD, wL = DL * trib / 1000, v['LL'] * trib / 1000          # klf
    wu = max(1.4 * wD, 1.2 * wD + 1.6 * wL)
    out = dict(M_FL_II=wu * Lj ** 2 / 8, V_FL_II=wu * Lj / 2, PhiMpx_II=0.9 * Fy * inf['Zx'] / 12,
               )
    # shear, AISC G2.1: phi_v = 1.0 and C_v1 = 1.0 when h/t_w <= 2.24 sqrt(E/F_y); otherwise phi_v = 0.9
    lim = 2.24 * math.sqrt(Es / Fy)
    phi_v = 1.0 if inf['h/tw'] <= lim else 0.9
    out['PhiVnx_II'] = phi_v * 0.6 * Fy * inf['d'] * inf['tw']
    out['_slender_web'] = inf['h/tw'] > lim
    if composite:
        # plastic stress distribution, AISC 360 I3.2a / Manual Part 3: concrete above the ribs, b_eff = min(L/4, s),
        # C_c = min(0.85 f'c b_eff t_c, A_s F_y, ΣQ_n), block depth a = C_c / (0.85 f'c b_eff)
        # the study's strength uses the deck's own topping t_c; added topping counts as weight only (conservative)
        hr, tc = v['Deck_Type'], v['selected_deck_topping_thickness']
        fc = v['f_prime_c']
        beff = min(Lj / 4, s) * 12
        SQn = one(v['Sigma_Qn_II'])
        AsFy = inf['A'] * Fy
        Cc = min(0.85 * fc * beff * tc, AsFy, SQn)
        a = Cc / (0.85 * fc * beff)
        d, bf, tf, tw = inf['d'], inf['bf'], inf['tf'], inf['tw']
        out['a_3_II'], out['Cc_3_II'] = a, Cc
        Cs = (AsFy - Cc) / 2                                   # steel in compression
        if Cs <= bf * tf * Fy:
            # PNA in the top flange at Y1 below the top of the steel (Manual Part 3):
            #   M_n = C_c (Y2 + Y1/2) + A_s F_y (d/2 - Y1/2),  Y2 = h_r + t_c - a/2
            Y1 = Cs / (bf * Fy)
            out['Y1_II'], out['Y2_II'] = Y1, hr + tc - a / 2
            out['Phi_Mn_II'] = 0.9 * (Cc * (hr + tc - a / 2 + Y1 / 2) + AsFy * (d / 2 - Y1 / 2)) / 12
            out['_case'] = 'Case 3a'
        else:
            # PNA in the web: the plastic neutral axis moves up from mid-depth by C_c / (2 t_w F_y), so
            #   M_n = M_p + C_c (Y2 + d/2) - C_c e/2,  e = C_c / (2 t_w F_y),  Y1 = d/2 - e
            e = Cc / (2 * tw * Fy)
            Mp = Fy * inf['Zx']
            out['Y1_II'] = d / 2 - e
            Y2_aisc, Y2_study = hr + tc - a / 2, hr + tc / 2
            out['Phi_Mn_II'] = 0.9 * (Mp + Cc * (Y2_study + d / 2) - Cc * e / 2) / 12      # the study's lever arm
            out['_Phi_Mn_aisc'] = 0.9 * (Mp + Cc * (Y2_aisc + d / 2) - Cc * e / 2) / 12    # C_c at a/2 below the slab top
            out['Y2_II'] = Y2_study
            out['_case'] = 'Case 3b'
    return out


def carbon(v, inf, gir, composite):
    """Embodied carbon of the bay (the paper's Section 2 take-off): steel, deck, studs, concrete (kg CO2e)."""
    Lj, Lg, N = v['Infill_Span'], v['Girder_Span'], v['NumInfill']
    area = Lj * Lg
    steel = inf['W'] * Lj * (N + 1) + gir['W'] * Lg                 # lb: N interior infills + one edge infill, one girder
    deck = v['selected_deck_SW'] * area
    studs = 0.0
    if composite:
        per = {1.5: 0.374, 2: 0.437, 3: 0.562}[v['Deck_Type']]      # lb per 3/4 in stud by deck height
        studs = per * (one(v['min_req_studs_II']) * (N + 1) + one(v['min_req_studs_IG']))
    depth = v['selected_deck_topping_thickness'] + v['Conc_Depth_in_Flute'] + (v.get('Additional_Topping') or 0)   # in
    conc = depth / 12 * v['conc_density'] * area                   # lb (density in pcf)
    EC = (steel * 1.22 + deck * 2.32 + studs * 1.27 + conc * v['Conc_ECV']) * 0.45359237
    return dict(steel_w=steel, steel_deck_w=deck, studs_w=studs if composite else None, conc_w=conc, EC=EC, EC_scaled=EC / area)


def run(verbose=True):
    rows, fails, notes = [], [], []
    seen_note = set()
    for system, kw in CASES:
        p = dict(BASE, **kw)
        e = eng.get_engine(system)
        res = e.design(p)
        if not res.get('ok'):
            continue
        for key in ('initial', 'best'):
            cap = res['captured'].get(key)
            if not cap:
                continue
            v = cap['values']
            st = res['states'][key]
            inf, gir = SHAPES.loc[st['Infill Sizes']], SHAPES.loc[st['Girder Sizes']]
            tag = f"{system[:4]} {p['girder_span']}x{p['infill_span']} c{p['conc_type']} d{p['deck_type']} {key}"
            ind = dg11(v, inf, gir)
            ind.update(strength(v, inf, gir, system == 'composite'))
            ind.update({k: x for k, x in carbon(v, inf, gir, system == 'composite').items() if x is not None})
            for k, x in ind.items():
                if k.startswith('_') or k not in v:
                    continue
                y = one(v[k])
                if isinstance(y, dict):
                    y = y.get('infill')
                if y is None or not isinstance(y, (int, float)):
                    continue
                rel = abs(x - y) / max(abs(y), 1e-12)
                rows.append((tag, k, x, y, rel))
                tol = 1e-6
                if k in ('PhiMpx_II', 'PhiVnx_II') and not (k == 'PhiVnx_II' and ind['_slender_web']):
                    # the Manual's Table 3-2 tabulates these to the whole kip-ft / kip; the study reads the table
                    if abs(x - y) > 0.5 + 1e-9:
                        fails.append(f'{tag}: {k} table {y:g} vs 0.9 F_y Z_x or φ_v 0.6 F_y d t_w = {x:.2f}')
                    else:
                        rows[-1] = (tag, k, x, y, 0.0)
                    continue
                if k == 'PhiVnx_II' and ind['_slender_web']:
                    notes.append(f'{tag}: {st["Infill Sizes"]} has h/tw > 2.24 sqrt(E/Fy); AISC gives phi_v = 0.9 ({x:.1f} kip), '
                                 f'the study table uses 1.0 ({y:.1f} kip)')
                    continue
                if k == 'Phi_Mn_II' and ind['_case'] != one(v['case_label_II']):
                    fails.append(f'{tag}: neutral axis case {ind["_case"]} vs the solver case {one(v["case_label_II"])}')
                if k == 'Phi_Mn_II' and (v.get('Additional_Topping') or 0) > 0:
                    notes.append(f'{tag}: {v["Additional_Topping"]:g} in of added topping is carried as weight; the strength '
                                 f'check uses the deck topping alone (t_c = {v["selected_deck_topping_thickness"]:g} in), conservative')
                if k == 'Phi_Mn_II' and '_Phi_Mn_aisc' in ind and k not in seen_note:
                    xa = ind['_Phi_Mn_aisc']
                    notes.append(f'{tag}: {st["Infill Sizes"]} PNA in the web; with C_c at a/2 below the slab top (AISC) φM_n would be '
                                 f'{xa:.1f} kip-ft, the study uses h_r + t_c/2 and gets {y:.1f} ({100 * (y / xa - 1):+.1f} %, conservative)')
                if rel > tol:
                    fails.append(f'{tag}: {k} engine {y:.6g} vs independent {x:.6g} ({100 * rel:.4f} %)')
    if verbose:
        n_ok = sum(1 for r in rows if r[4] <= 1e-6)
        print(f'{len(rows)} engine values recomputed independently; {n_ok} agree to 1e-6 (Table 3-2 values within their '
              f'rounding); {len(rows) - n_ok - len(fails)} differ for the documented reasons in the notes; {len(fails)} unexplained.')
        for x in notes:
            print('  note:', x)
        for x in fails:
            print('  DIFFERENT:', x)
    return rows, fails, notes


if __name__ == '__main__':
    _, f, _ = run()
    sys.exit(1 if f else 0)
