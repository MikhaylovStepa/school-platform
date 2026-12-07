RELOAD_OFFICE = "https://reload.net.ua/sborki-pk/ofisnye-kompyutery"
RELOAD_GAMING = "https://reload.net.ua/zbirky-pk/igrovi-kompyutery"
PROZORRO = "https://prozorro.gov.ua/tender/UA-2025-06-27-005235-a/print/limited-reporting/pdf?np=1#page=2"
BRAIN_100_HZ = "https://brain.com.ua/ukr/category/Monitory-c7682-45/filter=24973-86033415900/"
BRAIN_FULL_HD = "https://brain.com.ua/ukr/category/Monitory-c7682-45/filter=466-86005415500/"
BRAIN_BUDGET = "https://brain.com.ua/ukr/category/Monitory-c7682-45/filter=30102-86045216300/"
OPENSHOP_180_HZ = "https://openshop.ua/noutbuky-ta-komp-yutery/komp-yuterna-peryferiya/monitori/monitory-180-gerts/"

# Fixed, mixed order. IDs stay stable so links in student submissions remain usable.
# System units: ID, model, CPU, cores, base GHz, RAM GB, SSD GB, GPU, GPU type,
# video memory, price in UAH, source.
PC_CATALOG = [
    ("pc-r31", "Reload pk-i-00045", "Ryzen 5 5600", 6, "3,5", 16, 1000, "GeForce RTX 3060 Ti", "Дискретний", "8 ГБ", 42000, RELOAD_GAMING),
    ("pc-a18", "ARTLINE Business B18v14", "Ryzen 3 PRO 4350G", 4, "3,8", 16, 480, "Radeon Vega 6", "Інтегрований", "Спільна RAM", 13500, PROZORRO),
    ("pc-i56", "Iron_Core 605431702", "Ryzen 5 5600G", 6, "3,9", 16, 512, "Radeon Vega 7", "Інтегрований", "Спільна RAM", 25849, "https://hard.rozetka.com.ua/ua/605431702/p605431702/"),
    ("pc-r03", "Reload pk_o_0003 (б/в)", "Core i5-4590", 4, "3,3", 16, 512, "Intel HD Graphics 4600", "Інтегрований", "Спільна RAM", 4500, RELOAD_OFFICE),
    ("pc-r07", "Reload pk-i-0007", "Core i5-12400F", 6, "2,5", 16, 1000, "GeForce RTX 3050", "Дискретний", "8 ГБ", 44000, RELOAD_GAMING),
    ("pc-p46", "Iron_Core 4600G / 16 / 512", "Ryzen 5 4600G", 6, "3,7", 16, 512, "Radeon Vega 7", "Інтегрований", "Спільна RAM", 20799, "https://prom.ua/p3137551893-sistemnyj-blok-amd.html"),
    ("pc-d50", "Dell OptiPlex 5060 Micro (б/в)", "Core i5-8500T", 6, "2,1", 8, 500, "Intel UHD Graphics 630", "Інтегрований", "Спільна RAM", 11826, "https://compbest.com/ua/p3013645231-nettop-dell-optiplex.html"),
    ("pc-r11", "Reload pk-i-00011", "Ryzen 5 3600", 6, "3,6", 16, 1000, "GeForce RTX 2060 Super", "Дискретний", "8 ГБ", 38000, RELOAD_GAMING),
    ("pc-r17", "Reload pk-i-0017", "Ryzen 5 5600G", 6, "3,9", 16, 512, "Radeon Vega 7", "Інтегрований", "Спільна RAM", 26000, "https://reload.net.ua/zbirky-pk/igrovi-kompyutery/kompyuter-amd-ryzen-5-5600g-amd-radeon-vega-7-ddr4-16gb-ssd-512gb"),
    ("pc-r01", "Reload pk_o_0001", "Ryzen 3 3200G", 4, "3,6", 16, 512, "Radeon Vega 8", "Інтегрований", "Спільна RAM", 10000, RELOAD_OFFICE),
    ("pc-a45", "ARTLINE Business B45v17", "Ryzen 5 5600G", 6, "3,9", 32, 480, "Radeon Vega 7", "Інтегрований", "Спільна RAM", 16899.96, PROZORRO),
    ("pc-r05", "Reload pk-i-0005", "Core i5-12400F", 6, "2,5", 16, 1000, "GeForce RTX 3060", "Дискретний", "12 ГБ", 42000, RELOAD_GAMING),
    ("pc-r02", "Reload pk_o_0002 (б/в)", "Core i7-4770", 4, "3,4", 16, 512, "Intel HD Graphics 4600", "Інтегрований", "Спільна RAM", 5500, RELOAD_OFFICE),
    ("pc-r49", "Reload pk-i-00049", "Ryzen 5 4500", 6, "3,6", 16, 512, "Radeon RX 580", "Дискретний", "8 ГБ", 25000, RELOAD_GAMING),
    ("pc-r08", "Reload pk-i-0008", "Ryzen 5 5600", 6, "3,5", 16, 1000, "GeForce RTX 3050", "Дискретний", "8 ГБ", 42000, RELOAD_GAMING),
]

# Monitors: ID, model, diagonal in inches, resolution, refresh Hz, price, source.
MONITOR_CATALOG = [
    ("m-lg27", "LG 27U421A-B", "27", "1920 × 1080", 100, 4999, BRAIN_100_HZ),
    ("m-aoc", "AOC 24G42E", "23,8", "1920 × 1080", 180, 5607, OPENSHOP_180_HZ),
    ("m-vinga", "Vinga 24S110-11B", "23,8", "1920 × 1080", 100, 3199, BRAIN_100_HZ),
    ("m-msi", "MSI PRO MP273QW E2", "27", "2560 × 1440", 100, 8599, BRAIN_100_HZ),
    ("m-ev120", "EvroMedia i-24 120Hz", "23,8", "1920 × 1080", 120, 3588, BRAIN_BUDGET),
    ("m-lenovo", "Lenovo R25i-30", "24,5", "1920 × 1080", 180, 5999, BRAIN_FULL_HD),
    ("m-acer", "Acer SA242YH1bi", "23,8", "1920 × 1080", 100, 3603, BRAIN_100_HZ),
    ("m-lg24", "LG 24U421A-B", "23,8", "1920 × 1080", 100, 3999, BRAIN_100_HZ),
    ("m-view", "ViewSonic VX24G1-HD", "23,8", "1920 × 1080", 180, 5072, OPENSHOP_180_HZ),
    ("m-2e", "2E A2425B", "23,8", "1920 × 1080", 100, 3249, BRAIN_BUDGET),
    ("m-ph27", "Philips 27E1N1100A/00", "27", "1920 × 1080", 100, 5399, BRAIN_100_HZ),
    ("m-lg-game", "LG 24G411A-B", "23,8", "1920 × 1080", 144, 4599, "https://brain.com.ua/ukr/Monitor_LG_24G411A-B-p1313854.html"),
    ("m-ev100", "EvroMedia i-24 100Hz", "23,8", "1920 × 1080", 100, 3456, BRAIN_100_HZ),
    ("m-giga", "GIGABYTE GS27FC", "27", "1920 × 1080", 180, 6363, OPENSHOP_180_HZ),
    ("m-ph24", "Philips 24E1N1100A/00", "23,8", "1920 × 1080", 100, 3615, BRAIN_FULL_HD),
]
