from typing import List, Optional
from pydantic import BaseModel, Field


class ProductItem(BaseModel):
    conproductcode: Optional[str] = Field(None, description="Item / product code")
    conqty: Optional[str] = Field(None, description="Quantity as a string, e.g. '1'")


class JRCTallyEntry(BaseModel):
    maincategory: Optional[str] = None
    subcategory: Optional[str] = None
    salesperson: Optional[str] = None
    pono: Optional[str] = None
    podate: Optional[str] = None
    buyername: Optional[str] = None
    buyerdepartment: Optional[str] = None
    buyeraddress1: Optional[str] = None
    buyeraddress2: Optional[str] = None
    buyeraddress3: Optional[str] = None
    buyertaluk: Optional[str] = None
    buyerdistrict: Optional[str] = None
    buyerpincode: Optional[str] = None
    buyerphone: Optional[str] = None
    buyercontact: Optional[str] = None
    buyermail: Optional[str] = None
    buyermobile: Optional[str] = None
    buyerstate: Optional[str] = None
    bstatecode: Optional[str] = None
    bgst: Optional[str] = None
    consigneeno: Optional[str] = None
    consigneename: Optional[str] = None
    condepartment: Optional[str] = None
    conaddress1: Optional[str] = None
    conaddress2: Optional[str] = None
    conaddress3: Optional[str] = None
    contaluk: Optional[str] = None
    condistrict: Optional[str] = None
    constatecode: Optional[str] = None
    conpincode: Optional[str] = None
    concontact: Optional[str] = None
    conmobile: Optional[str] = None
    conphone: Optional[str] = None
    conemail: Optional[str] = None
    product_list: List[ProductItem] = Field(default_factory=list)


class JRCTallyOutput(BaseModel):
    jrctally: List[JRCTallyEntry] = Field(default_factory=list)
    popdf: Optional[str] = None


def validate_po_data(po: JRCTallyOutput) -> Optional[str]:
    """Validates that consignees, PO numbers, and product quantities were extracted cleanly."""
    if not po.jrctally:
        return "No consignee entries extracted in jrctally."

    for idx, entry in enumerate(po.jrctally, start=1):
        if not entry.pono:
            return f"Consignee #{idx} is missing pono."
        if not entry.product_list:
            return f"Consignee #{idx} has no items in product_list."
        for item in entry.product_list:
            if not item.conproductcode:
                return f"Consignee #{idx} has a product with missing conproductcode."
            try:
                if float(item.conqty or 0) <= 0:
                    return f"Consignee #{idx} ({item.conproductcode}) has invalid conqty: {item.conqty}"
            except ValueError:
                return f"Consignee #{idx} ({item.conproductcode}) has non-numeric conqty: {item.conqty}"

    return None