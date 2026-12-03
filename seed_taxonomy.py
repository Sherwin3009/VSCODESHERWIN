from database import init_db, SessionLocal, CategoryTaxonomy, ConfigRule

init_db()

TAXONOMY = [
    {
        "category_name": "UPS / BATTERIES",
        "description": "Online UPS, offline UPS, SMF batteries, inverter batteries, battery racks, power backup systems.",
        "default_maincategory": "JR CPC PL DEBTORS",
        "default_salesperson": "RAMACHANDRAN",
        "subcategory_prefix": "EL",
    },
    {
        "category_name": "IP CAMERA",
        "description": "CCTV, IP surveillance cameras, dome cameras, bullet cameras, PTZ, NVR, PoE camera accessories.",
        "default_maincategory": "JR CPC PL DEBTORS",
        "default_salesperson": "RAMACHANDRAN",
        "subcategory_prefix": "EL",
    },
    {
        "category_name": "WIRING",
        "description": "Electrical wiring, power cables, MCB, DB boxes, conduits, earthing, installation electrical accessories.",
        "default_maincategory": "JR CPC PL DEBTORS",
        "default_salesperson": "RAMACHANDRAN",
        "subcategory_prefix": "EL",
    },
    {
        "category_name": "LAN",
        "description": "Networking, Cat6 cables, patch panels, network switches, RJ45, racks, structured cabling, Wi-Fi APs.",
        "default_maincategory": "JR CPC PL DEBTORS",
        "default_salesperson": "RAMACHANDRAN",
        "subcategory_prefix": "EL",
    },
]

KNOWN_TENDERS = [
    ("33857", "UPS / BATTERIES"),
    ("IT02", "IP CAMERA"),
    ("0038", "LAN"),
]

db = SessionLocal()
try:
    for item in TAXONOMY:
        if not db.query(CategoryTaxonomy).filter_by(category_name=item["category_name"]).first():
            db.add(CategoryTaxonomy(**item))

    for prefix, cat in KNOWN_TENDERS:
        if not db.query(ConfigRule).filter_by(tender_prefix=prefix).first():
            db.add(ConfigRule(tender_prefix=prefix, category_name=cat, source="MANUAL", confidence=1.0))

    db.commit()
    print("Seeded CategoryTaxonomy and Tier-1 ConfigRules successfully.")
finally:
    db.close()