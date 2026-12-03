"""Fictional shop signs for the alley zone - the pure rules of WP-26 (J-56).

No `import unreal`; standard library only, so the editor step that places the signs (WP-26) and
tools/tests import the same rules. Nothing here draws: a sign is text fields only (name, an optional
sub-line, the shop kind) - fonts, atlas and placement are WP-26's.

- Which building gets a shop: WP-22 section 7-1 - a neighbourhood-facility building (근린생활시설)
  has a shop on the ground floor; the zone file gives each fronting building its main use (`usage`,
  A9) and the tile builder's use group (`category`, 2 = 근린생활·판매·상가·시장·숙박·위락). Houses
  and flats get none.
- The kind comes from the use: 제1종근린생활시설 -> everyday shops, 제2종근린생활시설 -> eating,
  drinking and services, 판매·상가·시장 -> shops; a building with no use name but category 2 draws
  from all of them. The pools are a design choice from general knowledge of Seoul alleys, not a
  reading of the building law.
- The name is made only from the word lists below (a prefix and the kind's word), picked by a SHA-256
  of (seed, building id, try) - the same building gets the same sign on every machine, and another
  seed gives another zone. Real shop names are never looked up: `avoid` takes a set of real names to
  steer clear of (compared without spaces); the shipped blocklist is empty until a verified list
  exists.
- In one zone no two signs share a name (`zone_signs` adds each name to the set it avoids, buildings
  in id order).
"""

from __future__ import annotations

import hashlib
import unicodedata

PREFIXES = (
    "골목", "햇살", "모퉁이", "초록", "언덕", "달빛", "연두", "바람", "담장", "계단", "소나무", "별빛",
    "노을", "둥근", "하얀", "파란", "동네", "단골", "봄날", "솔길", "은행나무", "작은창", "빨간문", "돌담",
)  # fmt: skip
# kind -> (Korean word(s) for the kind on the sign, sub-lines)
KINDS = {
    "cafe": (("커피", "다방", "로스터리"), ("핸드드립 · 디저트", "테이크아웃", "직접 볶은 원두")),
    "restaurant": (("식당", "분식", "국수", "밥집"), ("백반 · 찌개", "점심 특선", "포장 됩니다")),
    "bar": (("포차", "호프", "주막"), ("저녁 6시부터", "오늘의 안주")),
    "bakery": (("베이커리", "빵집", "제과"), ("매일 아침 굽습니다", "식빵 · 케이크")),
    "laundry": (("세탁소", "빨래방"), ("수선 · 드라이", "운동화 세탁")),
    "salon": (("미용실", "헤어"), ("커트 · 펌", "예약 환영")),
    "shop": (("슈퍼", "상회", "마트"), ("생활용품", "연중무휴")),
    "pharmacy": (("약국",), ("처방 조제", "일반 의약품")),
    "realty": (("부동산", "공인중개사"), ("원룸 · 투룸", "상가 매매")),
    "studio": (("사진관", "공방", "화실"), ("증명사진", "체험 수업")),
    "academy": (("학원", "교습소"), ("초 · 중등", "소수 정예")),
}
POOL_1 = ("shop", "bakery", "laundry", "salon", "pharmacy", "cafe")  # 제1종근린생활시설
POOL_2 = ("restaurant", "cafe", "bar", "realty", "studio", "academy")  # 제2종근린생활시설
POOL_SALES = ("shop",)  # 판매·상가·시장
POOL_ANY = tuple(sorted(set(POOL_1) | set(POOL_2)))  # no use name, category 2
COMMERCIAL_CATEGORY = 2  # == golmok_tools.basemap.buildings USAGE_CATEGORIES code 2
MAX_TRIES = 64
SUB_CHANCE = 2  # 1 in SUB_CHANCE signs has no sub-line
REAL_NAME_BLOCKLIST: frozenset[str] = frozenset()  # WP-26 fills it only from a verified list


def _num(*key) -> int:
    text = "\x1f".join(str(k) for k in key)
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")


def normalize_name(name: str) -> str:
    """The form names are compared in: NFC, no whitespace."""
    return "".join(unicodedata.normalize("NFC", name).split())


def shop_pool(usage: str | None, category: int | None = None) -> tuple[str, ...]:
    """The shop kinds a building may get; () for a building with no shop."""
    u = usage or ""
    if "제1종근린생활" in u:
        return POOL_1
    if "제2종근린생활" in u or "근린생활" in u:
        return POOL_2
    if any(w in u for w in ("판매", "상가", "시장")):
        return POOL_SALES
    if not u and category == COMMERCIAL_CATEGORY:
        return POOL_ANY
    return ()


def shop_sign(
    building_id: str,
    usage: str | None,
    category: int | None = None,
    *,
    seed: int = 0,
    avoid: frozenset[str] | set[str] = REAL_NAME_BLOCKLIST,
) -> dict | None:
    """The sign of one building: {"building_id", "kind", "name", "sub"} ("sub" may be ""), or None
    when the building has no shop. ValueError when every try gives a name in `avoid`."""
    pool = shop_pool(usage, category)
    if not pool:
        return None
    kind = pool[_num(seed, building_id, "kind") % len(pool)]
    words, subs = KINDS[kind]
    banned = {normalize_name(a) for a in avoid}
    for k in range(MAX_TRIES):
        prefix = PREFIXES[_num(seed, building_id, k, "prefix") % len(PREFIXES)]
        name = f"{prefix} {words[_num(seed, building_id, k, 'word') % len(words)]}"
        if normalize_name(name) not in banned:
            plain = _num(seed, building_id, "sub") % SUB_CHANCE == 0
            sub = "" if plain else subs[_num(seed, building_id, "line") % len(subs)]
            return {"building_id": building_id, "kind": kind, "name": name, "sub": sub}
    raise ValueError(f"no free sign name for {building_id} ({kind}) in {MAX_TRIES} tries")


def zone_signs(
    buildings: list[dict], *, seed: int = 0, avoid: frozenset[str] | set[str] = REAL_NAME_BLOCKLIST
) -> list[dict]:
    """Signs for the zone file's fronting buildings (dicts with id, usage, category), in id order, no
    name twice."""
    taken = set(avoid)
    out = []
    for b in sorted(buildings, key=lambda b: b["id"]):
        s = shop_sign(b["id"], b.get("usage"), b.get("category"), seed=seed, avoid=taken)
        if s is not None:
            taken.add(s["name"])
            out.append(s)
    return out
