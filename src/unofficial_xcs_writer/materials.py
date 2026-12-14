"""A catalog of real xTool Studio materials, for `XCSGenerator.set_material()`.

This is the material counterpart to `machines.py`, built the same way:
every entry comes from a real xTool Studio export (the npm package's
`xs_samples/Material_*.xs`, saved from xTool Studio v1.11.9 on a P2S),
never a guess.

A canvas's material lives in two places in `devices/device-<id>.json`
(`.xs` only):

- `processing[canvasId].modes.LASER_PLANE.data`: `material` (xTool's
  numeric id; `0` means none) and `thickness` (mm).
- `customProjectData.materialNameMap[canvasId]`: `{id, name, thickness?}`,
  where `name` maps a locale code to the display name. `thickness` is
  present for some materials and absent for others (see
  `name_map_thickness`); what decides that is unknown.

Ids look machine-independent, but whether a machine *offers* a material
is a separate question this catalog can't answer.

Real exports also store the material's recommended settings (power,
speed and so on) on each processing profile. Those are not reproduced:
they differ per material, processing type and machine. Selecting a
material labels the canvas; power and speed still come from each
display's `processing` argument.

Two more ids are known but have no export to read their name map from,
so they are not listed: `1` (1/8"(3mm) Basswood Plywood) and `1423`
(1/8"(3mm) MDF Board). Pass them as a `MaterialProfile` if needed.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class MaterialProfile:
    """One xTool Studio material.

    Attributes:
        name: xTool Studio's English display name, also the catalog key.
        id: xTool's numeric material id.
        names: Display name per locale code (`en`, `de`, `ja`, ...), as
            stored in `materialNameMap`.
        thickness: Thickness in mm the source export was saved with; the
            default for `set_material()`.
        name_map_thickness: `materialNameMap`'s own `thickness`, for the
            materials whose export has one.
    """

    name: str
    id: int
    names: dict[str, str] = field(hash=False)
    thickness: float
    name_map_thickness: float | None = None


XTOOL_MATERIALS: dict[str, MaterialProfile] = {
    profile.name: profile
    for profile in (
        # Material_3mm_Birch_Plywood.xs
        MaterialProfile(
            name='1/8"(3mm) Birch Plywood',
            id=1137,
            names={
                "cs": "3mm březová překližka",
                "de": "3mm Birken-Sperrholz",
                "en": '1/8"(3mm) Birch Plywood',
                "es": "Contrachapado de abeto de 3mm",
                "fr": "3mm Birkenspeicherbois",
                "id": 'Kayu lapis birch 1/8" (3 mm)',
                "it": "Plywood di betulla da 3mm",
                "ja": "3mmバーチ合板",
                "ko": "3mm 자작나무 합판",
                "pl": "Sklejka brzozowa 3mm",
                "ru": "Березовая фанера 3мм",
                "sl": "3mm breza vezanega lesa",
                "uk": "Березова фанера 3мм",
                "vi": 'Ván ép birch 1/8" (3 mm)',
                "zh": "3mm桦木胶合板",
                "zh-hant": "3mm桦木胶合板",
            },
            thickness=3,
            name_map_thickness=3,
        ),
        # Material_3mm_Black_Acrylic.xs
        MaterialProfile(
            name='1/8"(3mm) Black Acrylic',
            id=970,
            names={
                "cs": 'Černý akryl 1/8" (3mm)',
                "de": "3mm schwarzes Acryl",
                "en": '1/8"(3mm) Black Acrylic',
                "es": 'Acrílico negro de 1/8" (3mm)',
                "fr": "3mm schwarzes Acrylique",
                "id": 'Akrilik Hitam 1/8" (3 mm)',
                "it": 'Acrilico nero da 1/8" (3mm)',
                "ja": '1/8" (3mm) ブラックアクリル',
                "ko": '1/8" (3mm) 검정 아크릴',
                "pl": 'Czarny akryl 1/8" (3mm)',
                "ru": 'Черный акрил 1/8" (3mm)',
                "sl": 'Črn akril 1/8" (3mm)',
                "uk": 'Чорний акрил 1/8" (3mm)',
                "vi": 'Acrylic đen 1/8" (3 mm)',
                "zh": "3mm黑色亚克力",
                "zh-hant": "3mm黑色亞克力",
            },
            thickness=3,
            name_map_thickness=3,
        ),
        # Material_1mm_Black_PU_Leather.xs
        MaterialProfile(
            name="Black PU Leather",
            id=1098,
            names={
                "cs": "Černá PU kůže",
                "de": "Schwarzes PU Leder",
                "en": "Black PU Leather",
                "es": "Cuero PU negro",
                "fr": "cuir PU Schwarzes",
                "id": "Kulit PU hitam",
                "it": "Pelle PU nera",
                "ja": "黒のPUレザー",
                "ko": "검정 PU 가죽",
                "pl": "Czarna skóra PU",
                "ru": "Черная PU кожа",
                "sl": "Črno PU usnje",
                "uk": "Чорна PU шкіра",
                "vi": "Da PU màu đen",
                "zh": "黑色PU皮革",
                "zh-hant": "黑色PU皮革",
            },
            thickness=1,
        ),
        # Material_2.3mm_Black_Sillicone.xs
        MaterialProfile(
            name="Black Silicone",
            id=861,
            names={
                "cs": "Černý silikon",
                "de": "schwarzes Silikon",
                "en": "Black Silicone",
                "es": "Silicona Negra",
                "fr": "Silicone noir",
                "id": "Silikon hitam",
                "it": "Silicone Nero",
                "ja": "黒いシリコン",
                "ko": "검은 실리콘",
                "pl": "Czarny silikon",
                "ru": "Черный силикон",
                "sl": "Črni silikon",
                "uk": "Чорний силікон",
                "vi": "Silicone đen",
                "zh": "黑色硅胶",
                "zh-hant": "黑色矽膠",
            },
            thickness=2.3,
        ),
        # Material_5mm_Blue_Denim.xs
        MaterialProfile(
            name="Blue Denim",
            id=1794,
            names={
                "cs": "Modrý denim",
                "de": "Dunkelblauer Cowboy",
                "en": "Blue Denim",
                "es": "Denim Azul",
                "fr": "Cowboy Dunkelblauer",
                "id": "Denim biru",
                "it": "Denim Blu",
                "ja": "青いデニム",
                "ko": "파란 데님",
                "pl": "Niebieski dżins",
                "ru": "Синий деним",
                "sl": "Modri denim",
                "uk": "Синій денім",
                "vi": "Denim xanh",
                "zh": "深蓝色牛仔布",
                "zh-hant": "深藍色牛仔布",
            },
            thickness=5,
        ),
        # Material_4mm_Clear_Soda_Lime_Glass.xs
        MaterialProfile(
            name="Clear Soda-Lime Glass",
            id=2514,
            names={
                "cs": "Průhledné sodno-vápenaté sklo",
                "de": "Klares Glas",
                "en": "Clear Soda-Lime Glass",
                "es": "Vidrio de sodalima claro",
                "fr": "du verre Klares",
                "id": "Kaca bening soda-kapur",
                "it": "Vetro sodocanico chiaro",
                "ja": "クリアソーダライムガラス",
                "ko": "투명 소다 석회 유리",
                "pl": "Przezroczyste szkło sodowo-wapniowe",
                "ru": "Прозрачное натриево-известковое стекло",
                "sl": "Prozorno soda-lime steklo",
                "uk": "Прозоре натрієво-вапнякове скло",
                "vi": "Kính trong soda-vôi",
                "zh": "透明钠钙玻璃",
                "zh-hant": "透明鈉鈣玻璃",
            },
            thickness=4,
            name_map_thickness=4,
        ),
        # Material_3mm_Clear_Transparent_Acrylic.xs
        MaterialProfile(
            name='1/8"(3mm) Clear Transparent Acrylic',
            id=886,
            names={
                "cs": 'Průhledný akryl 1/8" (3mm)',
                "de": "3mm Transparentes Acryl",
                "en": '1/8"(3mm) Clear Transparent Acrylic',
                "es": 'Acrílico transparente claro de 1/8" (3mm)',
                "fr": "3mm Acrylique transparent",
                "id": 'Akrilik transparan bening 1/8" (3 mm)',
                "it": 'Acrilico trasparente chiaro da 1/8" (3mm)',
                "ja": '1/8" (3mm) 透明アクリル',
                "ko": '1/8" (3mm) 투명 아크릴',
                "pl": 'Przezroczysty akryl 1/8" (3mm)',
                "ru": 'Прозрачный акрил 1/8" (3mm)',
                "sl": 'Prozoren akril 1/8" (3mm)',
                "uk": 'Прозорий акрил 1/8" (3mm)',
                "vi": 'Acrylic trong suốt 1/8" (3 mm)',
                "zh": "3mm透明亚克力",
                "zh-hant": "3mm透明亞克力",
            },
            thickness=3,
            name_map_thickness=3,
        ),
        # Material_2.3mm_Gray_Laser_Engraving_Rubber_Sheet.xs
        MaterialProfile(
            name="Grey Laser Engraving Rubber Sheet",
            id=2038,
            names={
                "cs": "Šedý gumový list pro laserové gravírování",
                "de": "Graue Gummimatte",
                "en": "Grey Laser Engraving Rubber Sheet",
                "es": "Hoja de goma para grabado láser gris",
                "fr": "Gravure laser grise feuille en caoutchouc",
                "id": "Lembar karet abu-abu untuk ukiran laser",
                "it": "Foglio di gomma per incisione laser grigio",
                "ja": "グレーのレーザー彫刻用ゴムシート",
                "ko": "회색 레이저 각인 고무 시트",
                "pl": "Szara gumowa arkusz do grawerowania laserowego",
                "ru": "Серая резиновая пластина для лазерной гравировки",
                "sl": "Siva gumijasta plošča za lasersko graviranje",
                "uk": "Сіра гумова пластина для лазерного гравіювання",
                "vi": "Tấm cao su màu xám dùng cho khắc laser",
                "zh": "灰色橡胶垫",
                "zh-hant": "灰色橡胶垫",
            },
            thickness=2.3,
            name_map_thickness=2.3,
        ),
        # Material_1mm_Red_Cardstock_9oz.xs
        MaterialProfile(
            name="Red Cardstock-9oz(300g)",
            id=2060,
            names={
                "cs": "Červený karton-9oz(300g)",
                "de": "300g dunkelrotes Kartenpapier",
                "en": "Red Cardstock-9oz(300g)",
                "es": "Cartulina Roja-9oz(300g)",
                "fr": "300g Papier de carte noir",
                "id": "Karton Merah - 9oz (300g)",
                "it": "Cartoncino Rosso-9oz(300g)",
                "ja": "赤いカートン-9oz(300g)",
                "ko": "빨간 카드지-9oz(300g)",
                "pl": "Czerwony karton-9oz(300g)",
                "ru": "Красный картон-9oz(300g)",
                "sl": "Rdeči karton-9oz(300g)",
                "uk": "Червоний картон-9oz(300g)",
                "vi": "Giấy bìa đỏ - 9oz (300g)",
                "zh": "300g深红色卡纸",
                "zh-hant": "300g深紅色卡紙",
            },
            thickness=1,
        ),
        # Material_Silver_Anodized_Aluminum.xs
        MaterialProfile(
            name="Silver Anodized Aluminum",
            id=4010,
            names={
                "cs": "Stříbrný eloxovaný hliník",
                "de": "Silber eloxiertes Aluminium",
                "en": "Silver Anodized Aluminum",
                "es": "Aluminio anodizado plateado",
                "fr": "Aluminium anodisé argenté",
                "id": "Aluminium anodized perak",
                "it": "Alluminio anodizzato argento",
                "ja": "シルバーアルマイトアルミニウム",
                "ko": "실버 아노다이징 알루미늄",
                "nl": "Zilver geanodiseerd aluminium",
                "pl": "Srebrne anodowane aluminium",
                "ru": "Серебристый анодированный алюминий",
                "sl": "Srebrni eloksirani aluminij",
                "uk": "Сріблястий анодований алюміній",
                "vi": "Nhôm anod màu bạc",
                "zh": "银色阳极氧化铝",
                "zh-hant": "銀色陽極氧化鋁",
            },
            thickness=1,
            name_map_thickness=1,
        ),
        # Material_5mm_Square_Rock_Coaster.xs
        MaterialProfile(
            name="Square Rock Coaster",
            id=164,
            names={
                "cs": "Čtvercový kamenný podtácek",
                "de": "Square Rock Coaster",
                "en": "Square Rock Coaster",
                "es": "Posavasos de roca cuadrada",
                "fr": "Square Rock Coaster",
                "id": "Tatakan batu persegi",
                "it": "Sottobicchiere in pietra quadrata",
                "ja": "四角い岩のコースター",
                "ko": "사각형 바위 컵받침",
                "pl": "Kwadratowy kamienny podkład",
                "ru": "Квадратная каменная подставка",
                "sl": "Kvadratni kamniti podstavek",
                "uk": "Квадратна кам'яна підставка",
                "vi": "Lót ly đá vuông",
                "zh": "方形岩石杯垫",
                "zh-hant": "方形岩石杯垫",
            },
            thickness=5,
            name_map_thickness=5,
        ),
    )
}
"""Known materials, keyed by `MaterialProfile.name`."""
