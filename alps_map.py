"""
Rhaetian Alps — SOIUSA classification and the hut-governing territories.

Same design, frame and colours as Figure 1 (rhaetian_map.py), with Copernicus DEM relief:

  * the SOIUSA polygons of the Rhaetian Alps (M. Accorsi, published by ARPA Piemonte) as fills:
    one hue per section, one shade of it per subsection (numbered), mountain groups faintly outlined;
  * the territories of the hut-governing entities as coloured bands along the inside of their
    borders (one band per entity where territories are shared), over Copernicus DEM relief;
  * a table: share of each subsection's area lying in each territory (computed by overlay).

Usage
-----
    python alps_map.py <natural-earth-geojson-dir> [--soiusa data/soiusa_retiche.geojson] [--out ...]

The SOIUSA file is not in the repository; download it with the command in README.md.
"""

import argparse
import os
import re

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.legend_handler import HandlerTuple
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path
import matplotlib.patheffects as pe

import rhaetian_map as rm
from rhaetian_map import C, ENTITIES, TERRITORIES, proj

# ════════════════════════════════════════════════════════════════════════════
# CONFIG
# ════════════════════════════════════════════════════════════════════════════

FRAME = (8.85, 12.10, 45.72, 47.55)

# Colour scheme: the SOIUSA layer is shown by fills, the hut-governing entities by edges.
#   * each section has its own muted hue, and its subsections are shades of that hue;
#   * each territory has a coloured band along the inside of its border, in the colour of the
#     entity that runs huts there; shared territories get one band per entity, side by side
#     (outermost = first entity);
#   * lines, numbers and labels of the SOIUSA layer in one dark ink.
INK = "#2B2D33"
SECTION_COLOUR = {"II/A-15": INK, "II/A-16": INK, "II/C-28": INK}
SECTION_HUE = {"II/A-15": "#5F7FB0", "II/A-16": "#A8739B", "II/C-28": "#8C9E5E"}
SHADES = (0.20, 0.58)     # lightest / darkest share of the section hue in a subsection fill
BAND_PT = 2.3             # width of one territory band (points)
RELIEF = (0.40, 0.24)     # shadow / highlight strength (Figure 1: 0.50 / 0.30)
TABLE_RAMP = "#59616B"    # cell shading: white -> this colour with the share
SECTION_NAMES = {"II/A-15": ("Western Rhaetian Alps", 9.30, 46.98),
                 "II/A-16": ("Eastern Rhaetian Alps", 11.62, 47.22),
                 "II/C-28": ("Southern Rhaetian Alps", 11.30, 46.00)}

# subsection code -> (number, English name, label offset in points)
SUBSECTIONS = {
    "II/A-15.I":    (1,  "Oberhalbstein Range", (0, -13)),
    "II/A-15.II":   (2,  "Albula Alps", (0, -13)),
    "II/A-15.III":  (3,  "Bernina Range", (0, -13)),
    "II/A-15.IV":   (4,  "Livigno Range", (0, -13)),
    "II/A-15.V":    (5,  "Sesvenna Range", (0, -13)),
    "II/A-15.VI":   (6,  "Silvretta, Samnaun, Verwall", (0, 13)),
    "II/A-15.VII":  (7,  "Plessur Range", (0, -13)),
    "II/A-15.VIII": (8,  "Rätikon", (0, 13)),
    "II/A-16.I":    (9,  "Ötztal Alps", (0, -13)),
    "II/A-16.II":   (10, "Stubai Alps", (0, 13)),
    "II/A-16.III":  (11, "Sarntal Alps", (0, -13)),
    "II/C-28.I":    (12, "Ortler Alps", (0, -13)),
    "II/C-28.II":   (13, "Nonstal Alps", (0, -13)),
    "II/C-28.III":  (14, "Adamello-Presanella Alps", (-13, 0)),
    "II/C-28.IV":   (15, "Brenta Dolomites", (13, 0)),
}

# Hand-placed markers where the automatic point collides with other labels (lon, lat)
LABEL_AT = {"II/A-15.III": (9.93, 46.36), "II/C-28.III": (10.58, 46.17), "II/C-28.IV": (10.90, 46.20)}

# Table columns: territory key -> entities (as on the map)
COLUMNS = [("GR", ["SAC"]), ("LI", ["LAV"]), ("VBG", ["DAV", "OEAV"]), ("TIR", ["DAV", "OEAV"]),
           ("SO", ["CAI"]), ("BS", ["CAI"]), ("BZ", ["CAI", "AVS", "APS"]), ("TN", ["SAT"])]
SAMPLE_KM = 1.0          # grid spacing for the area shares

COUNTRY_LABELS = [("SWITZERLAND", 9.05, 46.25), ("AUSTRIA", 11.75, 47.42), ("GERMANY", 10.20, 47.50),
                  ("ITALY", 11.75, 45.80)]
LI_LABEL = ("LIECHTENSTEIN", 9.15, 47.38, 9.53, 47.14)

SOURCE = ("SOIUSA sections, subsections and groups of the Rhaetian Alps (Marazzi 2005), polygons digitised by "
          "M. Accorsi, published by ARPA Piemonte (webgis.arpa.piemonte.it). "
          "Shares: area of each subsection by territory, computed on a 1 km grid.\n"
          "Base map: Natural Earth 1:10m Cultural and Physical Vectors (public domain). Projection: ETRS89-LAEA Europe "
          "(EPSG:3035). Map: author's elaboration.")


def subsection_shades():
    """Shade of the section hue for each subsection; neighbours in numbering get distant shades."""
    out = {}
    for sec in SECTION_HUE:
        codes = sorted([c for c in SUBSECTIONS if c.startswith(sec + ".")], key=lambda c: SUBSECTIONS[c][0])
        n = len(codes)
        levels = np.linspace(SHADES[0], SHADES[1], n)
        order = list(range(0, n, 2)) + list(range(1, n, 2))      # 0,2,4,..,1,3,..
        for c, k in zip(codes, order):
            out[c] = rm.tint(SECTION_HUE[sec], levels[k])
    return out


def draw_territory_bands(ax, ne_dir):
    """Coloured band(s) along the inside of each territory's border, one per entity."""
    adm0 = rm.load(os.path.join(ne_dir, "ne_10m_admin_0_countries.geojson"))
    adm1 = rm.load(os.path.join(ne_dir, "ne_10m_admin_1_states_provinces.geojson"))
    idx = {("admin1", f["properties"]["admin"], f["properties"]["name"]): f["geometry"] for f in adm1}
    idx.update({("admin0", f["properties"]["ADMIN"], f["properties"]["ADMIN"]): f["geometry"] for f in adm0})
    country_ents = {ctry: ents for lvl, ctry, name, ents in TERRITORY_LIST if lvl == "admin0"}
    # units with their own arrangement: the country's entity band on the outer side of their border
    # (clipped to the country; the inner half is covered by the unit's own bands)
    for lvl, ctry, name, ents in TERRITORY_LIST:
        if lvl == "admin1" and ctry in country_ents:
            clip = PathPatch(rm.geom_to_path(idx[("admin0", ctry, ctry)]), transform=ax.transData)
            band = PathPatch(rm.geom_to_path(idx[(lvl, ctry, name)]), fc="none",
                             ec=ENTITIES[country_ents[ctry][0]]["colour"], lw=2 * BAND_PT,
                             joinstyle="round", zorder=2.49)
            band.set_clip_path(clip)
            ax.add_patch(band)
            band.set_clip_box(ax.bbox)
    for i, (lvl, ctry, name, ents) in enumerate(TERRITORY_LIST):
        path = rm.geom_to_path(idx[(lvl, ctry, name)])
        clip = PathPatch(path, transform=ax.transData)
        n = len(ents)
        for k, e in enumerate(ents):                 # first entity narrowest and on top = outermost
            band = PathPatch(path, fc="none", ec=ENTITIES[e]["colour"], lw=2 * BAND_PT * (k + 1),
                             joinstyle="round", zorder=2.5 + i * 0.01 - k * 0.001)
            band.set_clip_path(clip)
            ax.add_patch(band)
            band.set_clip_box(ax.bbox)


def sub_code(codice):
    m = re.match(r"(II/[A-C]-\d+\.[IVX]+)", codice.strip())
    return m.group(1) if m else None


def label_point(paths):
    """A point well inside the largest polygon (grid search: farthest from its outline)."""
    p = max(paths, key=lambda q: np.ptp(q.vertices[:, 0]) * np.ptp(q.vertices[:, 1]))
    (x0, y0), (x1, y1) = p.get_extents().get_points()
    xs, ys = np.meshgrid(np.linspace(x0, x1, 40), np.linspace(y0, y1, 40))
    pts = np.c_[xs.ravel(), ys.ravel()]
    inside = pts[p.contains_points(pts)]
    v = p.vertices
    d = np.min(np.hypot(inside[:, None, 0] - v[None, :, 0], inside[:, None, 1] - v[None, :, 1]), axis=1)
    return inside[np.argmax(d)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ne_dir")
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--soiusa", default=os.path.join(here, "data", "soiusa_retiche.geojson"))
    ap.add_argument("--out", default="Rhaetian_alps_soiusa_map")
    args = ap.parse_args()

    rm.use_laea()
    rm.set_fonts()
    rm.RELIEF_DARK, rm.RELIEF_LIGHT = RELIEF
    global TERRITORY_LIST
    TERRITORY_LIST = list(rm.F1_TERRITORIES)
    rm.F1_TERRITORIES = []          # no territory fills: territories are drawn as edge bands
    groups = rm.load(args.soiusa)
    rings = [r for f in groups for poly in rm.rings_of(f["geometry"]) for r in poly[:1]]

    fig = plt.figure(figsize=(16.54, 11.69), facecolor=C["paper"])       # A3 landscape
    ax = fig.add_axes([0.012, 0.085, 0.70, 0.905])
    ax.set_anchor("W")
    rm.draw_base(ax, args.ne_dir, FRAME, territory_labels=True, section_labels=None, relief=True,
                 country_labels=COUNTRY_LABELS, li_label=LI_LABEL, study_polys=rings, section_lines=False)

    draw_territory_bands(ax, args.ne_dir)
    ax.text(*proj(9.215, 46.06), "Lake Como", rotation=62, ha="center", va="center", size=9, style="italic",
            color="#2C6E96", zorder=6.2, path_effects=[pe.withStroke(linewidth=2.2, foreground="white")])
    shade = subsection_shades()

    # groups (faint), subsections (outlined), sections (bold)
    by_sub, by_sec = {}, {}
    for f in groups:
        code = sub_code(f["properties"]["CODICE"])
        ax.add_patch(PathPatch(rm.geom_to_path(f["geometry"]), fc=shade[code], ec=shade[code], lw=0.3,
                               zorder=2.2))
        by_sub.setdefault(code, []).append(f["geometry"])
        by_sec.setdefault(code.split(".")[0], []).append(f["geometry"])
        col = SECTION_COLOUR[code.split(".")[0]]
        ax.add_patch(PathPatch(rm.geom_to_path(f["geometry"]), fc="none", ec=col, lw=0.4, alpha=0.45,
                               ls=(0, (2, 1.5)), zorder=4.95))
    for code, geoms in by_sub.items():
        ax.add_patch(PathPatch(rm.dissolved_edges(geoms), fc="none", ec=SECTION_COLOUR[code.split(".")[0]],
                               lw=1.0, zorder=5.0))
    for code, geoms in by_sec.items():
        ax.add_patch(PathPatch(rm.dissolved_edges(geoms), fc="none", ec=SECTION_COLOUR[code], lw=2.8,
                               alpha=0.9, zorder=5.05))

    for code, (name, lon, lat) in SECTION_NAMES.items():
        ax.text(*proj(lon, lat), f"{name.upper()}\n{code}", ha="center", va="center", size=10.5,
                weight="bold", color=SECTION_COLOUR[code], zorder=6.5, linespacing=1.15,
                path_effects=[pe.withStroke(linewidth=3, foreground="white")])

    sub_paths = {code: [rm.geom_to_path(g) for g in geoms] for code, geoms in by_sub.items()}
    for code, (n, en, off) in SUBSECTIONS.items():
        if code not in sub_paths:
            continue
        col = SECTION_COLOUR[code.split(".")[0]]
        x, y = proj(*LABEL_AT[code]) if code in LABEL_AT else label_point(sub_paths[code])
        ax.plot(x, y, "o", ms=17, mfc="white", mec=col, mew=1.6, zorder=9)
        ax.text(x, y, str(n), ha="center", va="center", size=10, weight="bold", color=col, zorder=9.1)
        ha = "center" if off[0] == 0 else ("right" if off[0] < 0 else "left")
        va = "center" if off[1] == 0 else ("top" if off[1] < 0 else "bottom")
        ax.annotate(en, (x, y), xytext=off, textcoords="offset points", ha=ha, va=va, size=8.8,
                    style="italic", color=col, zorder=9.1,
                    path_effects=[pe.withStroke(linewidth=2.6, foreground="white")])

    rm.draw_scale_north(ax, FRAME, km=25)
    rm.draw_locator(fig, ax, args.ne_dir, FRAME, width=0.16)

    # area shares: subsection x territory, on a regular grid
    adm0 = rm.load(os.path.join(args.ne_dir, "ne_10m_admin_0_countries.geojson"))
    adm1 = rm.load(os.path.join(args.ne_dir, "ne_10m_admin_1_states_provinces.geojson"))
    terr = {}
    for key, _ in COLUMNS:
        lvl, ctry, name = TERRITORIES[key][:3]
        for f in (adm0 if lvl == "admin0" else adm1):
            pr = f["properties"]
            if (lvl == "admin0" and pr["ADMIN"] == name) or (lvl == "admin1" and pr["admin"] == ctry and pr["name"] == name):
                terr[key] = rm.geom_to_path(f["geometry"])
    shares = {}
    for code, paths in sub_paths.items():
        allv = np.vstack([p.vertices for p in paths])
        (x0, y0), (x1, y1) = allv.min(axis=0), allv.max(axis=0)
        xs, ys = np.meshgrid(np.arange(x0, x1, SAMPLE_KM * rm.KM), np.arange(y0, y1, SAMPLE_KM * rm.KM))
        pts = np.c_[xs.ravel(), ys.ravel()]
        inside = np.zeros(len(pts), bool)
        for p in paths:
            inside |= p.contains_points(pts)
        pts = pts[inside]
        shares[code] = {k: 100.0 * terr[k].contains_points(pts).sum() / max(len(pts), 1) for k, _ in COLUMNS}
        shares[code]["_other"] = 100.0 - sum(shares[code].values())
        shares[code]["_km2"] = len(pts) * SAMPLE_KM ** 2

    def fmt(v):
        return "" if v < 0.5 else ("<1" if v < 1 else f"{v:.0f}")

    ax.apply_aspect()
    lx = ax.get_position().x1 + 0.012
    order = sorted(SUBSECTIONS, key=lambda c: SUBSECTIONS[c][0])
    rows = [f"{SUBSECTIONS[c][0]}  {SUBSECTIONS[c][1]}" for c in order]
    cols = [TERRITORIES[k][3] or "Liechtenstein" for k, _ in COLUMNS] + ["Elsewhere", "Area (km²)"]
    cells = [[fmt(shares[c][k]) for k, _ in COLUMNS] + [fmt(shares[c]["_other"]), f"{shares[c]['_km2']:,.0f}"]
             for c in order]
    tax = fig.add_axes([lx + 0.075, 0.40, 0.99 - lx - 0.08, 0.46]); tax.axis("off")
    tab = tax.table(cellText=cells, rowLabels=rows, colLabels=cols, loc="upper left", cellLoc="center")
    tab.auto_set_font_size(False); tab.set_fontsize(8.6)
    tab.scale(1, 1.55)
    for (r, c), cl in tab.get_celld().items():
        cl.set_edgecolor("#D9D4CA"); cl.set_linewidth(0.5)
        if r == 0 and c >= 0:
            cl.set_facecolor("white")
            cl.get_text().set_rotation(90); cl.get_text().set_va("bottom"); cl.set_height(cl.get_height() * 3.6)
            cl.get_text().set_fontsize(8.6)
        elif r > 0:
            cl.get_text().set_color(C["text"])
            if c == -1:
                cl._loc = "left"
                cl.set_facecolor(shade[order[r - 1]])
            elif c < len(COLUMNS):
                v = shares[order[r - 1]][COLUMNS[c][0]]
                if v >= 0.5:
                    share = 0.10 + 0.75 * v / 100
                    cl.set_facecolor(rm.tint(TABLE_RAMP, share))
                    if share > 0.55:
                        cl.get_text().set_color("white"); cl.get_text().set_weight("bold")
    # header: a coloured bar per entity under each territory name (as the bands on the map)
    fig.canvas.draw()
    for c, (key, ents) in enumerate(COLUMNS):
        cl = tab[0, c]
        x, y, w = cl.get_x(), cl.get_y(), cl.get_width()
        h = 0.012
        for k, e in enumerate(ents):
            tax.add_patch(plt.Rectangle((x + w * k / len(ents), y), w / len(ents), h, transform=tax.transAxes,
                                        fc=ENTITIES[e]["colour"], ec="none", zorder=5, clip_on=False))
    fig.text(lx, 0.975, "Share of each subsection's area by territory (%)", fontsize=11, ha="left", va="top",
             color=C["text"], weight="bold")

    # legend: SOIUSA shades, symbols, entity bands
    def shades_of(sec):
        return tuple(Patch(fc=rm.tint(SECTION_HUE[sec], v), ec="none")
                     for v in np.linspace(SHADES[0], SHADES[1], 4))
    sec_h = [shades_of(sec) for sec in SECTION_HUE]
    sec_l = [f"{SECTION_NAMES[sec][0]} ({sec}): one shade per subsection" for sec in SECTION_HUE]
    sym_h = [Line2D([], [], color=C["study"], lw=1.8),
             Line2D([], [], color=INK, lw=2.8, alpha=0.9),
             Line2D([], [], color=INK, lw=1.0),
             Line2D([], [], color=INK, lw=0.4, alpha=0.6, ls=(0, (2, 1.5))),
             Line2D([], [], ls="none", marker="o", ms=13, mfc="white", mec=INK, mew=1.6)]
    sym_l = ["Rhaetian Alps (study area)", "Section", "Subsection", "Mountain group",
             "Subsection number (as in the table)"]

    def band(ents):
        return tuple(Line2D([], [], color=ENTITIES[e]["colour"], lw=4.5, solid_capstyle="butt") for e in ents)
    key_h = [band([k]) for k in ENTITIES] + [band(["DAV", "OEAV"]), band(["CAI", "AVS", "APS"])]
    key_l = [f"{a['label']}  {a['name']}" for a in ENTITIES.values()] + [
        "Vorarlberg and Tyrol: DAV + ÖAV", "South Tyrol: CAI + AVS + APS"]
    hmap = {tuple: HandlerTuple(ndivide=None, pad=0)}
    leg1 = fig.legend(sec_h + sym_h, sec_l + sym_l, loc="upper left", bbox_to_anchor=(lx, 0.405), ncol=1,
                      frameon=False, fontsize=9.0, handlelength=3.0, handleheight=1.1, labelspacing=0.35,
                      labelcolor=C["text"], handler_map=hmap, title="SOIUSA classification",
                      title_fontsize=11, alignment="left")
    fig.legend(key_h, key_l, loc="lower left", bbox_to_anchor=(lx, 0.06), ncol=1,
               frameon=False, fontsize=9.0, handlelength=3.0, handleheight=1.0, labelspacing=0.35,
               labelcolor=C["text"], handler_map=hmap,
               title="Hut-governing entities (coloured band inside the territory border)",
               title_fontsize=11, alignment="left")
    fig.add_artist(leg1)

    fig.text(0.012, 0.012, SOURCE + "\n" + rm.DEM_CREDIT.strip(), ha="left", va="bottom", size=9,
             color=C["muted"], linespacing=1.4)
    for ext in ("png", "pdf", "svg"):
        fig.savefig(f"{args.out}.{ext}", dpi=300, facecolor=fig.get_facecolor())
    print("saved", args.out + ".{png,pdf,svg}")
    for c in order:
        print(SUBSECTIONS[c][0], SUBSECTIONS[c][1], {k: round(v) for k, v in shares[c].items() if v >= 0.5})


if __name__ == "__main__":
    main()
