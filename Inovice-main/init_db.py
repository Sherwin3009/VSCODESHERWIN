from database import Base, engine, SessionLocal, ConfigRule


def init():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.query(ConfigRule).filter_by(rule_type="tender_mapping").first()
        if not existing:
            db.add(
                ConfigRule(
                    rule_type="tender_mapping",
                    rule_payload={
                        "33857": {
                            "categories": ["WIRING", "UPS"],
                            "wiring_hints": ["33857-ADD", "lowercase final segment", "input wiring", "output wiring"],
                            "ups_hints": ["uppercase final segment", "battery", "exide", "amaron", "quanta"],
                        },
                        "33868": {"categories": ["LAN"], "hints": ["4u wall mount", "d-link"]},
                        "IT02": {"categories": ["IP CAMERA"], "tender_no": "0038", "hints": ["dome camera"]},
                    },
                )
            )
            db.commit()
            print("Tables created and default tender_mapping seeded.")
        else:
            print("Tables already exist.")
    finally:
        db.close()


if __name__ == "__main__":
    init()