
from types import MappingProxyType


SKILL_CATALOGUE = MappingProxyType({

    # ====================================
    # 1. Agriculture
    # ====================================

    "Agriculture": (
        "Paddy Harvesting",
        "Crop Planting",
        "Seed Sowing",
        "Rice Transplanting",
        "Tractor Operation",
        "Irrigation Management",
        "Crop Weeding",
        "Fertilizer Application",
        "Fruit Picking",
        "Vegetable Harvesting",
    ),

    # ====================================
    # 2. Construction
    # ====================================

    "Construction": (
        "Bricklaying",
        "Concrete Mixing",
        "Cement Plastering",
        "Tile Installation",
        "Building Painting",
        "Carpentry",
        "Steel Reinforcement",
        "Scaffolding",
        "Roof Installation",
        "Flooring Installation",
    ),

    # ====================================
    # 3. Household Services
    # ====================================

    "Household Services": (
        "House Cleaning",
        "Laundry",
        "Dishwashing",
        "Domestic Cooking",
        "Housekeeping",
        "Ironing Clothes",
        "Childcare",
        "Elderly Assistance",
        "Window Cleaning",
        "Home Organization",
    ),

    # ====================================
    # 4. Electrical
    # ====================================

    "Electrical": (
        "Electrical Wiring",
        "Switchboard Installation",
        "Electrical Maintenance",
        "Motor Repair",
        "Fan Installation",
        "Lighting Installation",
        "Solar Panel Installation",
        "Inverter Maintenance",
        "Electrical Fault Diagnosis",
        "Appliance Repair",
    ),

    # ====================================
    # 5. Plumbing
    # ====================================

    "Plumbing": (
        "Pipe Installation",
        "Pipe Repair",
        "Water Leakage Repair",
        "Bathroom Fitting Installation",
        "Water Tank Installation",
        "Drain Cleaning",
        "Pump Installation",
        "Water Heater Installation",
        "Tap Repair",
        "Sanitary Fixture Maintenance",
    ),

    # ====================================
    # 6. Transportation
    # ====================================

    "Transportation": (
        "Car Driving",
        "Truck Driving",
        "Delivery Van Driving",
        "Auto Rickshaw Driving",
        "Commercial Driving",
        "Two-Wheeler Delivery",
        "Bus Driving",
        "Route Navigation",
        "Passenger Transportation",
        "Goods Transportation",
    ),

    # ====================================
    # 7. Manufacturing
    # ====================================

    "Manufacturing": (
        "Machine Operation",
        "Assembly Line Work",
        "Metal Fabrication",
        "Welding",
        "Quality Inspection",
        "Production Assistance",
        "Material Processing",
        "Equipment Cleaning",
        "Industrial Packaging",
        "CNC Machine Operation",
    ),

    # ====================================
    # 8. Warehouse and Logistics
    # ====================================

    "Warehouse and Logistics": (
        "Inventory Management",
        "Order Picking",
        "Product Packing",
        "Goods Loading",
        "Goods Unloading",
        "Stock Counting",
        "Forklift Operation",
        "Shipment Sorting",
        "Barcode Scanning",
        "Dispatch Coordination",
    ),

    # ====================================
    # 9. Mechanical and Automotive
    # ====================================

    "Mechanical and Automotive": (
        "Vehicle Maintenance",
        "Engine Repair",
        "Tyre Replacement",
        "Oil Changing",
        "Brake Repair",
        "Vehicle Washing",
        "Mechanical Fitting",
        "Two-Wheeler Repair",
        "Battery Maintenance",
        "Vehicle Diagnostics",
    ),

    # ====================================
    # 10. Food and Hospitality
    # ====================================

    "Food and Hospitality": (
        "Commercial Cooking",
        "Food Preparation",
        "Kitchen Assistance",
        "Food Serving",
        "Hotel Housekeeping",
        "Bakery Assistance",
        "Catering Services",
        "Restaurant Service",
        "Food Packaging",
        "Beverage Preparation",
    ),

    # ====================================
    # 11. Retail and Sales
    # ====================================

    "Retail and Sales": (
        "Customer Service",
        "Cashier Operations",
        "Retail Sales",
        "Shelf Stocking",
        "Product Display",
        "Billing Operations",
        "Store Assistance",
        "Sales Promotion",
        "Order Management",
        "Customer Communication",
    ),

    # ====================================
    # 12. Security
    # ====================================

    "Security": (
        "Security Guard Services",
        "Access Control",
        "Visitor Registration",
        "CCTV Monitoring",
        "Facility Patrolling",
        "Parking Management",
        "Gate Management",
        "Crowd Management",
        "Incident Reporting",
        "Emergency Response",
    ),

    # ====================================
    # 13. Gardening and Landscaping
    # ====================================

    "Gardening and Landscaping": (
        "Gardening",
        "Lawn Maintenance",
        "Tree Planting",
        "Plant Pruning",
        "Grass Cutting",
        "Nursery Maintenance",
        "Garden Irrigation",
        "Landscape Maintenance",
        "Soil Preparation",
        "Composting",
    ),

    # ====================================
    # 14. Textile and Tailoring
    # ====================================

    "Textile and Tailoring": (
        "Tailoring",
        "Sewing Machine Operation",
        "Fabric Cutting",
        "Embroidery",
        "Garment Stitching",
        "Clothing Alteration",
        "Textile Weaving",
        "Fabric Inspection",
        "Garment Finishing",
        "Pattern Cutting",
    ),

    # ====================================
    # 15. General Labour
    # ====================================

    "General Labour": (
        "Material Handling",
        "General Cleaning",
        "Moving Assistance",
        "Site Preparation",
        "Manual Excavation",
        "Equipment Handling",
        "Event Setup",
        "Furniture Assembly",
        "Waste Collection",
        "General Maintenance",
    ),

})


def get_catalogue_entries() -> tuple[
    tuple[str, str], ...
]:

    return tuple(
        (name, category)

        for category, names
        in SKILL_CATALOGUE.items()

        for name in names
    )


TOTAL_CATEGORIES = len(SKILL_CATALOGUE)

TOTAL_SKILLS = len(get_catalogue_entries())
