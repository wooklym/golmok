"""Procedural materials built from Python (no hand-made binary assets).

    import golmok.materials as m; m.build_facade_material(overwrite=True)

M_BasemapFacade reads the vertex data written by golmok-basemap:
    TEXCOORD_0  walls: (distance along wall, height above base) in meters; roofs: ENU x, y in meters
    TEXCOORD_1  (floor height m, category)  category: 0 other, 1 residential, 2 commercial,
                3 office, 4 industrial, 5 public; +100 for roofs
    COLOR_0     per-building wall tint, sRGB-encoded bytes (golmok-basemap PALETTE). UE hands the
                VertexColor node the bytes / 255 without decoding, so the shader converts sRGB to linear;
                without it the walls came out pale (brick 150,72,58 showed as 202,145,131, greys near white).
It draws window bays per floor, shop fronts on commercial ground floors and a concrete roof, so the
LOD1 boxes read as buildings at a distance (D-004). At night a hash-picked share of the windows lights
up (FACADE_EMISSIVE_HLSL -> Emissive Color, QA1-N) and the windows get frames and sills.
"""

import os

import unreal

from . import cc0_textures

MATERIAL_DIR = "/Game/Golmok/Materials"
FACADE_NAME = "M_BasemapFacade"
TERRAIN_NAME = "M_BasemapTerrain"
ZONE_SCAN_NAME = "M_ZoneScan"  # WP-06 zone scans (virtual-texture sampler)
ZONE_SCAN_NOVT_NAME = "M_ZoneScan_NoVT"  # fallback parent for textures that could not be made VT
DEFAULT_TEXTURE = "/Engine/EngineResources/DefaultTexture.DefaultTexture"
WEATHER_MPC = "/Game/Golmok/Weather/MPC_GolmokWeather"  # scalars RainIntensity, Wetness, PuddleAmount (golmok.weather_setup)
SIGN_ATLAS_PNG = "Golmok/Signs/sign_atlas.png"  # under Content; written by tools/scripts/make_sign_atlas.py
SIGN_ATLAS_NAME = "T_SignAtlas"
SIGN_ROWS = 16
BLACK_TEXTURE = "/Engine/EngineResources/Black.Black"

FACADE_HLSL = r"""
float cat = UV1.y;
float fh = max(UV1.x, 2.4);
float3 tintc = Tint.rgb;
tintc = lerp(pow((tintc + 0.055) / 1.055, 2.4), tintc / 12.92, step(tintc, 0.04045));
// QA8-C: CC0 textures (ambientCG). Colour maps add detail around their mean; the *N maps carry the
// OpenGL normal in R, G and roughness in B. Nrm is the world-space normal output of this node.
float2 ruv = UV0 / float2(4.0, 2.0);
float3 rc = Texture2DSample(ConcC, ConcCSampler, ruv).rgb;
float3 rnr = Texture2DSample(ConcN, ConcNSampler, ruv).rgb;
float2 wuv = float2(UV0.x, -UV0.y);
float3 bc = Texture2DSample(BrickC, BrickCSampler, wuv / 1.28).rgb;
float3 bnr = Texture2DSample(BrickN, BrickNSampler, wuv / 1.28).rgb;
float3 pc = Texture2DSample(PlasterC, PlasterCSampler, wuv / 2.5).rgb;
float3 pnr = Texture2DSample(PlasterN, PlasterNSampler, wuv / 2.5).rgb;
float3 vn = normalize(VN);
Nrm = vn;
// QA9-B: view ray in wall space (x along the wall in the direction u grows, y up, z into the wall).
float3 rvn = normalize(VN);
float3 rT = normalize(cross(float3(0.0, 0.0, 1.0), rvn) + float3(0.0001, 0.0, 0.0));
float rs = sign(ddx(UV0.x) * dot(ddx(WP), rT) + ddy(UV0.x) * dot(ddy(WP), rT) + 0.0000001);
float3 rv = -normalize(CamV);
float3 rd = float3(dot(rv, rT) * rs, rv.z, max(dot(rv, -rvn), 0.02));
if (cat > 99.5)
{
    float2 cell = floor(UV0 * 0.5);
    float n = frac(sin(dot(cell, float2(12.9898, 78.233))) * 43758.5453);
    float3 roof = lerp(float3(0.30, 0.30, 0.29), float3(0.40, 0.39, 0.37), n) * (rc / 0.482);
    Nrm = normalize(vn + float3(rnr.x * 2.0 - 1.0, 1.0 - rnr.y * 2.0, 0.0) * 0.6);
    return float4(roof * lerp(1.0, 0.6, Wet), lerp(lerp(0.75, 1.0, rnr.z), 0.25, Wet));
}
float u = UV0.x;
float v = UV0.y;
float storey = floor(v / fh);
float fv = frac(v / fh);
float bay = 2.8;
float fu = frac(u / bay);
float win = step(0.22, fu) * step(fu, 0.78) * step(0.32, fv) * step(fv, 0.82);
float commercial = step(1.5, cat) * step(cat, 2.5);
if (commercial > 0.5 && storey < 0.5)
{
    win = step(0.06, fu) * step(fu, 0.94) * step(0.04, fv) * step(fv, 0.86);
}
float office = step(2.5, cat) * step(cat, 3.5);
win = max(win, office * step(0.05, fu) * step(fu, 0.95) * step(0.15, fv) * step(fv, 0.92));
float storeyVar = 0.92 + 0.08 * frac(sin(storey * 17.31 + u * 0.013) * 43758.5453);
float3 wall = tintc * storeyVar;
// window frame (QA1-N): 6 % inset band of the window rect is the frame, a 4 %-of-storey band right
// below the window is the sill. The rect follows the category the same way the win steps above do.
float lo = 0.22;
float hi = 0.78;
float vlo = 0.32;
float vhi = 0.82;
if (office > 0.5)
{
    lo = 0.05;
    hi = 0.95;
    vlo = 0.15;
    vhi = 0.92;
}
if (commercial > 0.5 && storey < 0.5)
{
    lo = 0.06;
    hi = 0.94;
    vlo = 0.04;
    vhi = 0.86;
}
// QA13-H: house and office panes sit 14 cm behind the wall face. A pixel of the opening shows the pane where
// the view ray reaches it (fu and fv move along the ray); where the ray meets the side of the opening first,
// it shows the reveal. Ground-floor shop glass stays flush.
float recShop = commercial * step(storey, 0.5);
float2 recSh = rd.xy / max(rd.z, 0.3) * 0.14 * (1.0 - recShop);
float recIn0 = step(lo, fu) * step(fu, hi) * step(vlo, fv) * step(fv, vhi);
float fuR = fu + recSh.x / bay;
float fvR = fv + recSh.y / fh;
float recIn1 = step(lo, fuR) * step(fuR, hi) * step(vlo, fvR) * step(fvR, vhi);
float reveal = recIn0 * (1.0 - recIn1);
fu = lerp(fu, fuR, recIn0 * recIn1);
fv = lerp(fv, fvR, recIn0 * recIn1);
float inWin = step(lo, fu) * step(fu, hi) * step(vlo, fv) * step(fv, vhi);
float dU = min(fu - lo, hi - fu) / (hi - lo);
float dV = min(fv - vlo, vhi - fv) / (vhi - vlo);
float frame = inWin * max(step(dU, 0.06), step(dV, 0.06));
float sill = step(lo, fu) * step(fu, hi) * step(vlo - 0.04, fv) * step(fv, vlo);
// QA2-D wall detail. u and v are metres along and up the wall.
// Brick: reddish walls show the brick texture (QA8-C), half as detail on the tint, half in its own colour.
float redWall = step(wall.g * 1.4, wall.r) * step(wall.b * 1.6, wall.r);
float wlum = dot(wall, float3(0.333, 0.333, 0.333));
float3 brickCol = 0.5 * wall * (bc / float3(0.392, 0.170, 0.127)) + 0.5 * bc * (wlum / 0.23);
// Plaster: the plaster texture as detail on the tint, contrast raised 1.5 times.
float3 wallD = lerp(wall * lerp(float3(1.0, 1.0, 1.0), pc / float3(0.680, 0.653, 0.630), 1.5), brickCol, redWall);
// Grime: a dark band over the lowest 0.4 m and rain streaks under the sills.
float groundBand = 1.0 - smoothstep(0.0, 0.4, v);
float sn = frac(sin(floor(u / 0.1) * 91.7) * 4375.5);
float streak = step(lo, fu) * step(fu, hi) * step(fv, vlo - 0.04) * step(0.7, sn) * smoothstep(0.0, vlo, fv);
wallD *= lerp(1.0, 0.8, groundBand) * lerp(1.0, 0.88, streak);
// Shop sign: the top 14 % of a ground-floor shop bay is a sign board, one of six colours per bay,
// with the shop name in a contrasting colour.
float signBand = commercial * step(storey, 0.5) * step(0.86, fv) * step(0.03, fu) * step(fu, 0.97);
float sh = frac(sin(floor(u / bay) * 57.13 + 3.1) * 43758.5453);
float3 signCol = float3(0.55, 0.08, 0.06);
signCol = lerp(signCol, float3(0.06, 0.10, 0.35), step(0.17, sh));
signCol = lerp(signCol, float3(0.75, 0.60, 0.08), step(0.34, sh));
signCol = lerp(signCol, float3(0.85, 0.85, 0.82), step(0.50, sh));
signCol = lerp(signCol, float3(0.08, 0.32, 0.14), step(0.67, sh));
signCol = lerp(signCol, float3(0.80, 0.35, 0.05), step(0.84, sh));
float sv = (fv - 0.86) / 0.14;
// QA6-C: the letters are one row of the sign atlas (SignTex, SIGN_ROWS shop names), picked per bay.
// QA7-C: neighbouring bays never share a name (7 is coprime with 16); the building's tint shifts the start.
float nseed = floor(frac(dot(floor(Tint.rgb * 255.0 + 0.5), float3(0.2171, 0.1317, 0.3713))) * 16.0);
float srow = fmod(abs(floor(u / bay)) * 7.0 + nseed, 16.0);
float tu = (fu - 0.25) / 0.5;
float tv = (sv - 0.08) / 0.84;
float inText = step(0.0, tu) * step(tu, 1.0) * step(0.0, tv) * step(tv, 1.0);
float2 suv = float2(tu, (srow + 1.0 - tv) / 16.0);
float letters = inText * Texture2DSampleLevel(SignTex, SignTexSampler, suv, 0).r;
float3 letterCol = lerp(float3(0.95, 0.95, 0.92), float3(0.08, 0.08, 0.08), step(0.45, dot(signCol, float3(0.333, 0.333, 0.333))));
// QA9-B: a fake room behind every pane (interior mapping): the ray from the pane hits the back wall, a
// side wall, the floor or the ceiling of a box as wide and tall as the pane. Shops show shelves of goods.
float3 tq = floor(Tint.rgb * 255.0 + 0.5);
float tintSeed = dot(tq, float3(0.2171, 0.1317, 0.3713));
float shopG = commercial * step(storey, 0.5);
float2 wcell = float2(floor(u / bay), storey);
float h4 = frac(sin(dot(wcell, float2(27.613, 91.735)) + tintSeed) * 39247.1653);
float h5 = frac(sin(dot(wcell, float2(61.437, 83.129)) + tintSeed) * 17585.3543);
float h6 = frac(sin(dot(wcell, float2(17.371, 43.917)) + tintSeed) * 28461.7391);
float fuN = (fu - lo) / (hi - lo);
float fvN = (fv - vlo) / (vhi - vlo);
float leftHalf = step(h5, 0.5);
float curtain = (1.0 - shopG) * step(h4, 0.4) * (leftHalf * step(fuN, 0.5) + (1.0 - leftHalf) * step(0.5, fuN));
// A third of the shops have the shutter down.
float shut = shopG * step(frac(sin(floor(u / bay) * 91.37 + 1.7) * 43758.5453), 0.3);
float rW = (hi - lo) * bay;
float rH = (vhi - vlo) * fh;
float rD = lerp(3.2, 4.5, shopG);
float2 rp = float2(fuN * rW, fvN * rH);
float tx = (rd.x > 0.0 ? rW - rp.x : rp.x) / max(abs(rd.x), 0.0001);
float ty = (rd.y > 0.0 ? rH - rp.y : rp.y) / max(abs(rd.y), 0.0001);
float tz = rD / rd.z;
float rt = min(tx, min(ty, tz));
float3 hit = float3(rp, 0.0) + rd * rt;
float isBack = step(tz, min(tx, ty));
float isSide = (1.0 - isBack) * step(tx, ty);
float isFloor = (1.0 - isBack) * (1.0 - isSide) * step(rd.y, 0.0);
float3 paper = lerp(float3(0.66, 0.60, 0.50), float3(0.52, 0.58, 0.58), h6);
// Homes: a cupboard against the back wall. Shops: shelf boards every 0.42 m with boxes of goods on them.
float cupboard = step(hit.y, 1.0) * step(frac(hit.x / 1.9 + h5), 0.55);
float3 back = lerp(paper, float3(0.30, 0.20, 0.12), cupboard * (1.0 - shopG));
float2 gcell = floor(float2(hit.x / 0.28, hit.y / 0.42));
float gh = frac(sin(dot(gcell + wcell * 7.0, float2(12.9898, 78.233))) * 43758.5453);
float3 goods = lerp(float3(0.72, 0.18, 0.14), float3(0.18, 0.42, 0.70), step(0.33, gh));
goods = lerp(goods, float3(0.85, 0.72, 0.20), step(0.66, gh));
float shelfV = frac(hit.y / 0.42);
float3 shelf = lerp(goods * (0.75 + 0.25 * frac(gh * 7.0)), float3(0.80, 0.78, 0.72), step(0.80, shelfV));
shelf = lerp(shelf, float3(0.35, 0.33, 0.30), step(frac(hit.x / 0.28), 0.06) * step(shelfV, 0.80));
back = lerp(back, shelf, shopG * step(hit.y, 2.1));
float3 room = paper * 0.85;
room = lerp(room, float3(0.82, 0.82, 0.80), (1.0 - isBack) * (1.0 - isSide) * (1.0 - isFloor));
room = lerp(room, float3(0.34, 0.27, 0.20), isFloor);
room = lerp(room, back, isBack);
room *= lerp(1.0, 0.55, saturate(hit.z / rD));
// By day the unlit room is dim behind the glass; at grazing angles the pane takes the sky's colour.
float fres = pow(1.0 - rd.z, 4.0);
float3 glass = lerp(room * 0.20 + float3(0.012, 0.015, 0.018), float3(0.30, 0.36, 0.42), 0.55 * fres);
// Lace curtain on the pane (the same half the night light dims), with folds.
float3 lace = float3(0.74, 0.72, 0.66) * (0.88 + 0.12 * sin(fuN * 75.0));
glass = lerp(glass, lace, curtain * 0.85);
// Shop mullions: four panes of aluminium-framed glass.
float mull = shopG * step(frac(fuN * 4.0), 0.06);
glass = lerp(glass, float3(0.10, 0.10, 0.11), mull);
// QA11-C: house windows slide: an aluminium sash down the middle and a thin rail across the top third.
float sash = (1.0 - shopG) * max(step(abs(fuN - 0.5), 0.022), step(abs(fvN - 0.70), 0.012));
glass = lerp(glass, float3(0.50, 0.51, 0.50), sash);
// QA11-C: security bars on six in ten ground-floor house windows: upright steel rods and two flat rails.
float barHash = frac(h5 * 7.31 + h6 * 3.71);
float rods = step(abs(frac(fuN * 11.0) - 0.5), 0.07);
float rails = max(step(abs(fvN - 0.16), 0.016), step(abs(fvN - 0.84), 0.016));
float bars = (1.0 - shopG) * step(storey, 0.5) * step(barHash, 0.6) * max(rods, rails);
glass = lerp(glass, float3(0.66, 0.68, 0.70) * (0.75 + 0.25 * fvN), bars);
// Shutter: roll-down steel slats 9 cm apart, a little dirtier towards the ground.
float slat = sin(v * 69.8132);
float3 shutCol = float3(0.56, 0.57, 0.56) * (0.80 + 0.20 * slat) * lerp(0.82, 1.0, saturate(fvN * 2.0));
glass = lerp(glass, shutCol, shut);
float3 color = lerp(wallD, glass, win);
color = lerp(color, wall * 1.15, sill);
// QA11-C: the frame is aluminium on most houses and painted in the wall's dark tone on the rest.
color = lerp(color, lerp(float3(0.52, 0.53, 0.52), wall * 0.55, step(0.7, h6)), frame);
// QA13-H: the reveal is the wall's own surface: the top and the sides in shade, the bottom catching the light.
color = lerp(color, wallD * lerp(0.55, 0.95, step(fvR, vlo)), reveal);
float3 wnr = lerp(pnr, bnr, redWall);
float rough = lerp(lerp(0.6, 0.95, wnr.z), lerp(lerp(0.26, 0.7, curtain), 0.42, shut), win);
rough = lerp(rough, 0.45, win * saturate(sash + bars) * (1.0 - shut));
rough = lerp(rough, 0.6, frame);
rough = lerp(rough, 0.85, reveal);
color = lerp(color, lerp(signCol, letterCol, letters), signBand);
rough = lerp(rough, 0.35, signBand);
// Weather (QA1-W): MPC_GolmokWeather Wetness darkens and glosses the walls, sills and frames; the
// glass (win) keeps its own values, and the roof branched off above handles Wet on its own.
color *= lerp(1.0, 0.82, Wet * (1.0 - win));
rough = lerp(rough, min(rough, 0.45), Wet * (1.0 - win));
// World-space wall normal: the texture x runs along the wall (T), its y runs up.
float3 wallT = normalize(cross(float3(0.0, 0.0, 1.0), vn) + float3(0.0001, 0.0, 0.0));
float flatK = saturate(win + frame + sill + signBand);
Nrm = normalize(vn + (wallT * (wnr.x * 2.0 - 1.0) + float3(0.0, 0.0, 1.0) * (wnr.y * 2.0 - 1.0)) * 0.8 * (1.0 - flatK));
// The shutter slats tilt the normal up and down.
float slatK = win * shut * (1.0 - frame) * (1.0 - signBand);
Nrm = normalize(Nrm + float3(0.0, 0.0, 1.0) * cos(v * 69.8132) * 0.55 * slatK);
return float4(color, rough);
"""

WINDOW_EMISSIVE_NITS = 0.02  # base brightness of a lit window, baked into the shader text below

FACADE_EMISSIVE_HLSL = r"""
// QA9-B: view ray in wall space (x along the wall in the direction u grows, y up, z into the wall).
float3 rvn = normalize(VN);
float3 rT = normalize(cross(float3(0.0, 0.0, 1.0), rvn) + float3(0.0001, 0.0, 0.0));
float rs = sign(ddx(UV0.x) * dot(ddx(WP), rT) + ddy(UV0.x) * dot(ddy(WP), rT) + 0.0000001);
float3 rv = -normalize(CamV);
float3 rd = float3(dot(rv, rT) * rs, rv.z, max(dot(rv, -rvn), 0.02));
float cat = UV1.y;
if (cat > 99.5)
{
    return float3(0, 0, 0);
}
float fh = max(UV1.x, 2.4);
float u = UV0.x;
float v = UV0.y;
float storey = floor(v / fh);
float fv = frac(v / fh);
float bay = 2.8;
float fu = frac(u / bay);
float win = step(0.22, fu) * step(fu, 0.78) * step(0.32, fv) * step(fv, 0.82);
float commercial = step(1.5, cat) * step(cat, 2.5);
if (commercial > 0.5 && storey < 0.5)
{
    win = step(0.06, fu) * step(fu, 0.94) * step(0.04, fv) * step(fv, 0.86);
}
float office = step(2.5, cat) * step(cat, 3.5);
win = max(win, office * step(0.05, fu) * step(fu, 0.95) * step(0.15, fv) * step(fv, 0.92));
// The window rect used for this pixel's category (same values as the FACADE_HLSL frame block),
// needed below for the in-window gradient and curtain (QA1-N2).
float lo = 0.22;
float hi = 0.78;
float vlo = 0.32;
float vhi = 0.82;
if (office > 0.5)
{
    lo = 0.05;
    hi = 0.95;
    vlo = 0.15;
    vhi = 0.92;
}
if (commercial > 0.5 && storey < 0.5)
{
    lo = 0.06;
    hi = 0.94;
    vlo = 0.04;
    vhi = 0.86;
}
// QA13-H: the same recess as FACADE_HLSL, so the light sits on the pane and the reveal stays dark.
float recShop = commercial * step(storey, 0.5);
float2 recSh = rd.xy / max(rd.z, 0.3) * 0.14 * (1.0 - recShop);
float recIn0 = step(lo, fu) * step(fu, hi) * step(vlo, fv) * step(fv, vhi);
float fuR = fu + recSh.x / bay;
float fvR = fv + recSh.y / fh;
float recIn1 = step(lo, fuR) * step(fuR, hi) * step(vlo, fvR) * step(fvR, vhi);
float reveal = recIn0 * (1.0 - recIn1);
fu = lerp(fu, fuR, recIn0 * recIn1);
fv = lerp(fv, fvR, recIn0 * recIn1);
if (reveal > 0.5)
{
    return float3(0, 0, 0);
}
// QA7-C: the sign band glows a little so shop names read at night (same band, colours and atlas row as FACADE_HLSL).
float signBand = commercial * step(storey, 0.5) * step(0.86, fv) * step(0.03, fu) * step(fu, 0.97);
if (signBand > 0.5)
{
    float sh = frac(sin(floor(u / bay) * 57.13 + 3.1) * 43758.5453);
    float3 signCol = float3(0.55, 0.08, 0.06);
    signCol = lerp(signCol, float3(0.06, 0.10, 0.35), step(0.17, sh));
    signCol = lerp(signCol, float3(0.75, 0.60, 0.08), step(0.34, sh));
    signCol = lerp(signCol, float3(0.85, 0.85, 0.82), step(0.50, sh));
    signCol = lerp(signCol, float3(0.08, 0.32, 0.14), step(0.67, sh));
    signCol = lerp(signCol, float3(0.80, 0.35, 0.05), step(0.84, sh));
    float sv = (fv - 0.86) / 0.14;
    float nseed = floor(frac(dot(floor(Tint.rgb * 255.0 + 0.5), float3(0.2171, 0.1317, 0.3713))) * 16.0);
    float srow = fmod(abs(floor(u / bay)) * 7.0 + nseed, 16.0);
    float tu = (fu - 0.25) / 0.5;
    float tv = (sv - 0.08) / 0.84;
    float inText = step(0.0, tu) * step(tu, 1.0) * step(0.0, tv) * step(tv, 1.0);
    float letters = inText * Texture2DSampleLevel(SignTex, SignTexSampler, float2(tu, (srow + 1.0 - tv) / 16.0), 0).r;
    float3 letterCol = lerp(float3(0.95, 0.95, 0.92), float3(0.08, 0.08, 0.08), step(0.45, dot(signCol, float3(0.333, 0.333, 0.333))));
    return lerp(signCol, letterCol, letters) * 0.12;  // SIGN_EMISSIVE_NITS
}
if (win < 0.5)
{
    return float3(0, 0, 0);
}
// Tint is only a hash seed here (per-building night-light pattern), never a colour.
// Rounded to bytes first (QA1-N2): the sRGB decode leaves sub-byte noise per pixel, which shook the
// seed and made whole windows flicker like sand at grazing angles.
// QA9-B: a fake room behind every pane (interior mapping): the ray from the pane hits the back wall, a
// side wall, the floor or the ceiling of a box as wide and tall as the pane. Shops show shelves of goods.
float3 tq = floor(Tint.rgb * 255.0 + 0.5);
float tintSeed = dot(tq, float3(0.2171, 0.1317, 0.3713));
float shopG = commercial * step(storey, 0.5);
float2 wcell = float2(floor(u / bay), storey);
float h4 = frac(sin(dot(wcell, float2(27.613, 91.735)) + tintSeed) * 39247.1653);
float h5 = frac(sin(dot(wcell, float2(61.437, 83.129)) + tintSeed) * 17585.3543);
float h6 = frac(sin(dot(wcell, float2(17.371, 43.917)) + tintSeed) * 28461.7391);
float fuN = (fu - lo) / (hi - lo);
float fvN = (fv - vlo) / (vhi - vlo);
float leftHalf = step(h5, 0.5);
float curtain = (1.0 - shopG) * step(h4, 0.4) * (leftHalf * step(fuN, 0.5) + (1.0 - leftHalf) * step(0.5, fuN));
// A third of the shops have the shutter down.
float shut = shopG * step(frac(sin(floor(u / bay) * 91.37 + 1.7) * 43758.5453), 0.3);
float rW = (hi - lo) * bay;
float rH = (vhi - vlo) * fh;
float rD = lerp(3.2, 4.5, shopG);
float2 rp = float2(fuN * rW, fvN * rH);
float tx = (rd.x > 0.0 ? rW - rp.x : rp.x) / max(abs(rd.x), 0.0001);
float ty = (rd.y > 0.0 ? rH - rp.y : rp.y) / max(abs(rd.y), 0.0001);
float tz = rD / rd.z;
float rt = min(tx, min(ty, tz));
float3 hit = float3(rp, 0.0) + rd * rt;
float isBack = step(tz, min(tx, ty));
float isSide = (1.0 - isBack) * step(tx, ty);
float isFloor = (1.0 - isBack) * (1.0 - isSide) * step(rd.y, 0.0);
float3 paper = lerp(float3(0.66, 0.60, 0.50), float3(0.52, 0.58, 0.58), h6);
// Homes: a cupboard against the back wall. Shops: shelf boards every 0.42 m with boxes of goods on them.
float cupboard = step(hit.y, 1.0) * step(frac(hit.x / 1.9 + h5), 0.55);
float3 back = lerp(paper, float3(0.30, 0.20, 0.12), cupboard * (1.0 - shopG));
float2 gcell = floor(float2(hit.x / 0.28, hit.y / 0.42));
float gh = frac(sin(dot(gcell + wcell * 7.0, float2(12.9898, 78.233))) * 43758.5453);
float3 goods = lerp(float3(0.72, 0.18, 0.14), float3(0.18, 0.42, 0.70), step(0.33, gh));
goods = lerp(goods, float3(0.85, 0.72, 0.20), step(0.66, gh));
float shelfV = frac(hit.y / 0.42);
float3 shelf = lerp(goods * (0.75 + 0.25 * frac(gh * 7.0)), float3(0.80, 0.78, 0.72), step(0.80, shelfV));
shelf = lerp(shelf, float3(0.35, 0.33, 0.30), step(frac(hit.x / 0.28), 0.06) * step(shelfV, 0.80));
back = lerp(back, shelf, shopG * step(hit.y, 2.1));
float3 room = paper * 0.85;
room = lerp(room, float3(0.82, 0.82, 0.80), (1.0 - isBack) * (1.0 - isSide) * (1.0 - isFloor));
room = lerp(room, float3(0.34, 0.27, 0.20), isFloor);
room = lerp(room, back, isBack);
room *= lerp(1.0, 0.55, saturate(hit.z / rD));
if (shut > 0.5)
{
    return float3(0, 0, 0);
}
float h1 = frac(sin(dot(wcell, float2(12.9898, 78.233)) + tintSeed) * 43758.5453);
float h2 = frac(sin(dot(wcell, float2(39.346, 11.135)) + tintSeed) * 24634.6345);
float h3 = frac(sin(dot(wcell, float2(73.126, 57.221)) + tintSeed) * 13285.1927);
float litShare = lerp(0.50, 0.80, shopG);  // QA12-A: half the house windows are lit at night (was 35 %)
float nits = 0.02 * (0.8 + 0.8 * h3) * lerp(1.0, 1.2, shopG);  // 0.02 = WINDOW_EMISSIVE_NITS
float3 lamp = lerp(float3(0.80, 0.90, 1.0), float3(1.0, 0.72, 0.42), step(h2, 0.7));
// In-window variation (QA1-N2): vertical gradient over the window's own v-range (top 1.0, bottom 0.55),
// and curtains - 40 % of lit windows have one half of the pane (picked by hash) at 0.35x brightness.
float grad = lerp(0.55, 1.0, (fv - vlo) / (vhi - vlo));
float shade = grad * lerp(1.0, 0.35, curtain);
// QA2-A: a shop window reads as a display window, not a flat lit box: the lower 35 % (counter, shelves) is dim,
// and thin vertical mullions split the pane.
float shopShade = lerp(1.0, lerp(1.0, 0.3, step((fv - vlo) / (vhi - vlo), 0.35)) * lerp(1.0, 0.15, step(frac(fuN * 4.0), 0.06)), shopG);
// QA9-B: the light shows the room it is in (albedo around 0.5, so times 1.9 keeps the old brightness).
return lamp * (step(h1, litShare) * nits * shade * shopShade) * lerp(room * 1.9, float3(1.0, 1.0, 1.0), curtain);
"""

TERRAIN_HLSL = r"""
// Ground close-up detail (QA1-N2): the raw orthophoto reads as smeared blobs up close, so mute it
// toward asphalt and add grain (1.2 cm / 3.5 cm hash) plus 80 cm value-noise patches. WP is world
// position in cm; cell ids are folded with fmod before hashing so float32 precision survives far from 0.
float lum = dot(Base, float3(0.3, 0.59, 0.11));
float3 muted = lerp(float3(lum, lum, lum), Base, 0.5);
float3 asphalt = float3(0.16, 0.16, 0.17) * (0.6 + 0.8 * lum);
float3 col = lerp(muted, asphalt, 0.55);
// QA8-C: asphalt texture (ambientCG, CC0) instead of the hash grain: one repeat per 2 m, and a second
// sample at 7.3 m that breaks the visible tiling. AsphN: OpenGL normal in R, G and roughness in B.
float3 ac = Texture2DSample(AsphC, AsphCSampler, WP.xy / 200.0).rgb;
float3 anr = Texture2DSample(AsphN, AsphNSampler, WP.xy / 200.0).rgb;
float ac2 = Texture2DSample(AsphC, AsphCSampler, WP.xy / 730.0).g;
col *= (ac / 0.195) * lerp(1.0, ac2 / 0.195, 0.5);
float2 cell = floor(WP.xy / 80.0);
cell = fmod(cell, 4096.0);
float2 fr = frac(WP.xy / 80.0);
float sx = smoothstep(0.0, 1.0, fr.x);
float sy = smoothstep(0.0, 1.0, fr.y);
float n00 = frac(sin(dot(cell, float2(12.9898, 78.233))) * 43758.5453);
float n10 = frac(sin(dot(fmod(cell + float2(1.0, 0.0), 4096.0), float2(12.9898, 78.233))) * 43758.5453);
float n01 = frac(sin(dot(fmod(cell + float2(0.0, 1.0), 4096.0), float2(12.9898, 78.233))) * 43758.5453);
float n11 = frac(sin(dot(fmod(cell + float2(1.0, 1.0), 4096.0), float2(12.9898, 78.233))) * 43758.5453);
float nz = lerp(lerp(n00, n10, sx), lerp(n01, n11, sx), sy);
col *= 0.9 + 0.2 * nz;  // +-10 % light/dark patches
float rough = lerp(0.78, 0.95, nz) * lerp(0.85, 1.05, anr.z);
// Weather (QA1-W): MPC_GolmokWeather Wetness / PuddleAmount. Wet ground darkens and turns glossy.
col *= lerp(1.0, 0.55, Wet);
rough = lerp(rough, 0.30, Wet);
// Puddles: 250 cm value-noise cells, same corner-hash/smoothstep method as the 80 cm patches above,
// different hash constant (41.31, 17.77) so the two patterns do not line up. Puddle 0 -> no puddles.
float2 pcell = floor(WP.xy / 250.0);
pcell = fmod(pcell, 4096.0);
float2 pfr = frac(WP.xy / 250.0);
float psx = smoothstep(0.0, 1.0, pfr.x);
float psy = smoothstep(0.0, 1.0, pfr.y);
float p00 = frac(sin(dot(pcell, float2(41.31, 17.77))) * 43758.5453);
float p10 = frac(sin(dot(fmod(pcell + float2(1.0, 0.0), 4096.0), float2(41.31, 17.77))) * 43758.5453);
float p01 = frac(sin(dot(fmod(pcell + float2(0.0, 1.0), 4096.0), float2(41.31, 17.77))) * 43758.5453);
float p11 = frac(sin(dot(fmod(pcell + float2(1.0, 1.0), 4096.0), float2(41.31, 17.77))) * 43758.5453);
float pz = lerp(lerp(p00, p10, psx), lerp(p01, p11, psx), psy);
float pud = smoothstep(1.0 - 0.6 * Puddle, 1.05 - 0.6 * Puddle, pz) * step(0.01, Puddle);
col = lerp(col, col * 0.6, pud);
rough = lerp(rough, 0.04, pud);
// World-space normal: texture v runs along world +Y, so the OpenGL green (up in the image) is -Y.
Nrm = normalize(normalize(VN) + float3(anr.x * 2.0 - 1.0, 1.0 - anr.y * 2.0, 0.0) * 0.7 * (1.0 - pud));
return float4(col, rough);
"""


def _mel():
    return unreal.MaterialEditingLibrary


def _custom_input(name):
    # FCustomInput.InputName is EditAnywhere only, so the struct constructor takes no keywords (UE 5.8).
    ci = unreal.CustomInput()
    ci.set_editor_property("input_name", name)
    return ci


def _sign_atlas():
    """The sign-name atlas as a Texture2D, imported again from Content/Golmok/Signs/sign_atlas.png on every call.
    The engine's black texture when the PNG is missing or the import fails: the sign bands then have no letters."""
    png = os.path.join(unreal.Paths.project_content_dir(), SIGN_ATLAS_PNG)
    if not os.path.isfile(png):
        unreal.log_warning(f"materials: {png} missing - signs without letters")
        return unreal.EditorAssetLibrary.load_asset(BLACK_TEXTURE)
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", png)
    task.set_editor_property("destination_path", MATERIAL_DIR)
    task.set_editor_property("destination_name", SIGN_ATLAS_NAME)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    tex = unreal.EditorAssetLibrary.load_asset(f"{MATERIAL_DIR}/{SIGN_ATLAS_NAME}")
    if tex is None:
        unreal.log_warning(f"materials: import of {png} failed - signs without letters")
        return unreal.EditorAssetLibrary.load_asset(BLACK_TEXTURE)
    return tex


def _weather_param(mat, name, x, y):
    """Scalar `name` of MPC_GolmokWeather as a collection-parameter node (0.0 when the collection
    is missing, so the materials still build before golmok.weather_setup has run)."""
    mel = _mel()
    mpc = (
        unreal.EditorAssetLibrary.load_asset(WEATHER_MPC)
        if unreal.EditorAssetLibrary.does_asset_exist(WEATHER_MPC)
        else None
    )
    if mpc is not None:
        node = mel.create_material_expression(mat, unreal.MaterialExpressionCollectionParameter, x, y)
        node.set_editor_property("collection", mpc)
        node.set_editor_property("parameter_name", name)
        return node
    unreal.log_warning(
        f"materials: weather collection {WEATHER_MPC} missing - {name} kept at 0; "
        "run golmok.weather_setup first"
    )
    zero = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    zero.set_editor_property("r", 0.0)
    return zero


def _new_material(name, overwrite):
    path = f"{MATERIAL_DIR}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        if not overwrite:
            return unreal.EditorAssetLibrary.load_asset(path), False
        unreal.EditorAssetLibrary.delete_asset(path)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    return tools.create_asset(name, MATERIAL_DIR, unreal.Material, unreal.MaterialFactoryNew()), True


def build_facade_material(overwrite=False):
    """M_BasemapFacade; overwrite=True rebuilds the graph of an existing asset in place.

    In place, not delete-and-recreate, so the imported building meshes keep pointing at the same asset."""
    path = f"{MATERIAL_DIR}/{FACADE_NAME}"
    mel = _mel()
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.EditorAssetLibrary.load_asset(path)
        if not overwrite:
            return mat
        mel.delete_all_material_expressions(mat)
    else:
        mat, _ = _new_material(FACADE_NAME, False)

    uv0 = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -900, -100)
    uv0.set_editor_property("coordinate_index", 0)
    uv1 = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -900, 50)
    uv1.set_editor_property("coordinate_index", 1)
    tint = mel.create_material_expression(mat, unreal.MaterialExpressionVertexColor, -900, 200)

    custom = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -550, 0)
    custom.set_editor_property("code", FACADE_HLSL)
    custom.set_editor_property("description", "GolmokFacade")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT4)
    facade_inputs = ("UV0", "UV1", "Tint", "Wet", "SignTex", "BrickC", "BrickN", "PlasterC", "PlasterN", "ConcC", "ConcN", "VN", "CamV", "WP")
    custom.set_editor_property("inputs", [_custom_input(n) for n in facade_inputs])
    custom.set_editor_property("additional_outputs", [cc0_textures.custom_output("Nrm")])
    # QA8-C: CC0 brick, plaster and concrete textures; the node also writes the world-space normal.
    y = 620
    for pin, name, kind in (
        ("BrickC", "brick", "color"),
        ("BrickN", "brick", "nr"),
        ("PlasterC", "plaster", "color"),
        ("PlasterN", "plaster", "nr"),
        ("ConcC", "concrete", "color"),
        ("ConcN", "concrete", "nr"),
    ):
        mel.connect_material_expressions(cc0_textures.texture_object(mat, name, kind, -900, y), "", custom, pin)
        y += 130
    vn = mel.create_material_expression(mat, unreal.MaterialExpressionVertexNormalWS, -900, y)
    mel.connect_material_expressions(vn, "", custom, "VN")
    # QA9-B: camera vector and world position for the rooms behind the windows.
    camv = mel.create_material_expression(mat, unreal.MaterialExpressionCameraVectorWS, -900, y + 130)
    wpos = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -900, y + 260)
    mel.connect_material_expressions(camv, "", custom, "CamV")
    mel.connect_material_expressions(wpos, "", custom, "WP")
    mel.connect_material_property(custom, "Nrm", unreal.MaterialProperty.MP_NORMAL)
    mat.set_editor_property("tangent_space_normal", False)
    mel.connect_material_expressions(uv0, "", custom, "UV0")
    mel.connect_material_expressions(uv1, "", custom, "UV1")
    mel.connect_material_expressions(tint, "", custom, "Tint")
    # Weather (QA1-W): the facade reads Wetness from MPC_GolmokWeather (the emissive node keeps 3 inputs).
    wet = _weather_param(mat, "Wetness", -900, 350)
    mel.connect_material_expressions(wet, "", custom, "Wet")
    # QA6-C: shop names on the sign bands come from the atlas texture.
    sign = mel.create_material_expression(mat, unreal.MaterialExpressionTextureObject, -900, 480)
    sign.set_editor_property("texture", _sign_atlas())
    sign.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    mel.connect_material_expressions(sign, "", custom, "SignTex")

    rgb = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -250, -60)
    for ch, on in (("r", True), ("g", True), ("b", True), ("a", False)):
        rgb.set_editor_property(ch, on)
    alpha = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -250, 80)
    for ch, on in (("r", False), ("g", False), ("b", False), ("a", True)):
        alpha.set_editor_property(ch, on)
    mel.connect_material_expressions(custom, "", rgb, "")
    mel.connect_material_expressions(custom, "", alpha, "")
    mel.connect_material_property(rgb, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(alpha, "", unreal.MaterialProperty.MP_ROUGHNESS)

    emissive = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -550, 320)
    emissive.set_editor_property("code", FACADE_EMISSIVE_HLSL)
    emissive.set_editor_property("description", "GolmokFacadeEmissive")
    emissive.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    emissive.set_editor_property("inputs", [_custom_input(n) for n in ("UV0", "UV1", "Tint", "SignTex", "VN", "CamV", "WP")])
    mel.connect_material_expressions(vn, "", emissive, "VN")
    mel.connect_material_expressions(camv, "", emissive, "CamV")
    mel.connect_material_expressions(wpos, "", emissive, "WP")
    mel.connect_material_expressions(sign, "", emissive, "SignTex")
    mel.connect_material_expressions(uv0, "", emissive, "UV0")
    mel.connect_material_expressions(uv1, "", emissive, "UV1")
    mel.connect_material_expressions(tint, "", emissive, "Tint")
    mel.connect_material_property(emissive, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    # Basemap buildings are Nanite; without the saved usage flag the material fails outside the editor.
    mat.set_editor_property("used_with_nanite", True)

    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"Built {path}")
    return mat


def build_terrain_material(overwrite=False):
    """M_BasemapTerrain: orthophoto parameter "BaseColor" through TERRAIN_HLSL (close-up grain and
    patches, QA1-N2), matte, Nanite-ready. overwrite=True rebuilds the graph in place.

    Replaces the glTF importer's per-tile instances of the plugin's MI_Default_Opaque, whose parent
    lacks the Nanite usage flag (it cannot be saved from here and would break in packaged builds).
    In place, not delete-and-recreate (like build_facade_material), so the per-tile material
    instances keep a valid parent."""
    path = f"{MATERIAL_DIR}/{TERRAIN_NAME}"
    mel = _mel()
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.EditorAssetLibrary.load_asset(path)
        if not overwrite:
            return mat
        mel.delete_all_material_expressions(mat)
    else:
        mat, _ = _new_material(TERRAIN_NAME, False)

    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -500, 0)
    tex.set_editor_property("parameter_name", "BaseColor")
    tex.set_editor_property("texture", unreal.EditorAssetLibrary.load_asset(DEFAULT_TEXTURE))
    wp = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -500, 200)

    custom = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -300, 0)
    custom.set_editor_property("code", TERRAIN_HLSL)
    custom.set_editor_property("description", "GolmokTerrain")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT4)
    custom.set_editor_property("inputs", [_custom_input(n) for n in ("Base", "WP", "Wet", "Puddle", "AsphC", "AsphN", "VN")])
    custom.set_editor_property("additional_outputs", [cc0_textures.custom_output("Nrm")])
    # QA8-C: CC0 asphalt texture; the node also writes the world-space normal.
    mel.connect_material_expressions(cc0_textures.texture_object(mat, "asphalt", "color", -500, 560), "", custom, "AsphC")
    mel.connect_material_expressions(cc0_textures.texture_object(mat, "asphalt", "nr", -500, 690), "", custom, "AsphN")
    vn = mel.create_material_expression(mat, unreal.MaterialExpressionVertexNormalWS, -500, 820)
    mel.connect_material_expressions(vn, "", custom, "VN")
    mel.connect_material_property(custom, "Nrm", unreal.MaterialProperty.MP_NORMAL)
    mat.set_editor_property("tangent_space_normal", False)
    mel.connect_material_expressions(tex, "RGB", custom, "Base")
    mel.connect_material_expressions(wp, "", custom, "WP")
    # Weather (QA1-W): the ground reads Wetness and PuddleAmount from MPC_GolmokWeather.
    wet = _weather_param(mat, "Wetness", -500, 350)
    puddle = _weather_param(mat, "PuddleAmount", -500, 450)
    mel.connect_material_expressions(wet, "", custom, "Wet")
    mel.connect_material_expressions(puddle, "", custom, "Puddle")

    rgb = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, -60)
    for ch, on in (("r", True), ("g", True), ("b", True), ("a", False)):
        rgb.set_editor_property(ch, on)
    alpha = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, 80)
    for ch, on in (("r", False), ("g", False), ("b", False), ("a", True)):
        alpha.set_editor_property(ch, on)
    mel.connect_material_expressions(custom, "", rgb, "")
    mel.connect_material_expressions(custom, "", alpha, "")
    mel.connect_material_property(rgb, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(alpha, "", unreal.MaterialProperty.MP_ROUGHNESS)

    spec = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 300)
    spec.set_editor_property("r", 0.3)
    mel.connect_material_property(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    mat.set_editor_property("used_with_nanite", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"Built {path}")
    return mat


def terrain_instance(texture, parent, path):
    """Material instance of M_BasemapTerrain at `path` showing `texture` (created or updated)."""
    mel = _mel()
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mic = unreal.EditorAssetLibrary.load_asset(path)
    else:
        folder, name = path.rsplit("/", 1)
        mic = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mic, parent)
    mel.set_material_instance_texture_parameter_value(mic, "BaseColor", texture)
    mel.update_material_instance(mic)
    unreal.EditorAssetLibrary.save_loaded_asset(mic)
    return mic


def build_zone_scan_material(default_texture, vt=True, overwrite=False):
    """M_ZoneScan (vt=True) or M_ZoneScan_NoVT: TextureSampleParameter2D "BaseColor" whose default is
    `default_texture` (a virtual-texture sampler needs a VT texture there; zone_import passes the master's own
    T_ZoneScanDefault[_NoVT], never a zone texture, which a zone re-import would force-delete; design D6,
    runbook #10), sampler type SAMPLERTYPE_VIRTUAL_COLOR or SAMPLERTYPE_COLOR, Roughness 0.8, no normal,
    used_with_nanite. An existing material is only loaded unless overwrite=True (zone_import repairs its
    default in place)."""
    name = ZONE_SCAN_NAME if vt else ZONE_SCAN_NOVT_NAME
    mat, created = _new_material(name, overwrite)
    if not created:
        return mat
    mel = _mel()
    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -500, 0)
    tex.set_editor_property("parameter_name", "BaseColor")
    if default_texture is not None:
        tex.set_editor_property("texture", default_texture)
    sampler = "SAMPLERTYPE_VIRTUAL_COLOR" if vt else "SAMPLERTYPE_COLOR"
    if hasattr(unreal, "MaterialSamplerType") and hasattr(unreal.MaterialSamplerType, sampler):
        tex.set_editor_property("sampler_type", getattr(unreal.MaterialSamplerType, sampler))
    else:
        unreal.log_warning(
            f"materials: MaterialSamplerType.{sampler} unavailable; set the BaseColor sampler type of "
            f"{name} by hand (runbook #10)"
        )
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 200)
    rough.set_editor_property("r", 0.8)
    mel.connect_material_property(tex, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat.set_editor_property("used_with_nanite", True)  # zone chunks are Nanite meshes
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"Created {MATERIAL_DIR}/{name}")
    return mat


def zone_scan_instance(texture, parent, path):
    """Material instance of M_ZoneScan / M_ZoneScan_NoVT at `path` showing `texture` (created or updated)."""
    return terrain_instance(texture, parent, path)
