"""Canonical blueprint & exact Decimal financial definitions for IntelliBid demo datasets."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

SYNTHETIC_BANNER = "SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY"
PROJECT_NAME = "Integrated Multispeciality Hospital & Research Centre, Pune"
AUTHORITY_NAME = "Demonstration Infrastructure Development Authority"
TENDER_REF = "DEMO-HOSP-2026-001"
EVAL_REFERENCE_DATE = "2026-06-15"
BID_SUBMISSION_DEADLINE = "15-07-2026 at 17:00"
CORRIGENDUM_SUBMISSION_DEADLINE = "29-07-2026 at 17:00"
PROJECT_DURATION_MONTHS = 24
ESTIMATED_BUDGET = Decimal("1200000000.00")  # INR 120 Crore
EMD_AMOUNT = Decimal("12000000.00")  # INR 1.20 Crore
MIN_ANNUAL_TURNOVER = Decimal("1800000000.00")  # INR 180 Crore
MIN_FINANCIAL_RESOURCES = Decimal("240000000.00")  # INR 24 Crore

# (code_prefix, discipline_name, item_specs_list)
# Each item spec: (item_no, description, unit, qty_str, rate_str, specs_tag)
DISCIPLINE_TEMPLATES: list[tuple[str, str, list[tuple[str, str, str, str, str]]]] = [
    (
        "CIV",
        "Civil and Earthwork",
        [
            (
                "1.1",
                "Site clearing, grubbing, and leveling hospital campus",
                "Sqm",
                "18000",
                "180.00",
            ),
            (
                "1.2",
                "Bulk excavation in soft soil up to 3.0m depth with disposal",
                "Cum",
                "22000",
                "320.00",
            ),
            (
                "1.3",
                "Rock excavation up to 4.5m depth by controlled mechanical splitting",
                "Cum",
                "4500",
                "1450.00",
            ),
            (
                "1.4",
                "Dewatering foundation trenches during monsoon execution",
                "Hours",
                "1200",
                "950.00",
            ),
            (
                "1.5",
                "Shoring and sheet piling for basement retention up to 6.0m depth",
                "Sqm",
                "2400",
                "4200.00",
            ),
            (
                "1.6",
                "Pre-construction anti-termite chemical barrier treatment (IS 6313)",
                "Sqm",
                "14500",
                "210.00",
            ),
            (
                "1.7",
                "Compacted murrum sub-base filling under hospital raft foundation",
                "Cum",
                "8500",
                "880.00",
            ),
            (
                "1.8",
                "Plain cement concrete PCC M15 levelling course 150mm thick",
                "Cum",
                "1600",
                "5800.00",
            ),
            (
                "1.9",
                "Crystalline integral waterproofing beneath basement raft 6mm coat",
                "Sqm",
                "9200",
                "950.00",
            ),
            (
                "1.10",
                "Brickwork 230mm thick in CM 1:6 for basement service shafts",
                "Cum",
                "1100",
                "6400.00",
            ),
            (
                "1.11",
                "Autoclaved Aerated Concrete (AAC) blockwork 200mm thick",
                "Cum",
                "4800",
                "6200.00",
            ),
            (
                "1.12",
                "AAC blockwork 100mm thick internal partition in OPD wards",
                "Sqm",
                "11500",
                "1350.00",
            ),
            (
                "1.13",
                "Basement retaining wall external HDPE drainage dimple membrane",
                "Sqm",
                "3800",
                "760.00",
            ),
            (
                "1.14",
                "Backfilling around foundation with selected excavated earth",
                "Cum",
                "9400",
                "340.00",
            ),
            (
                "1.15",
                "HDPE pipe 200mm dia perimeter subsoil french drain with geotextile",
                "Rmt",
                "950",
                "1850.00",
            ),
            (
                "1.16",
                "Bituminous damp proof course 40mm thick at plinth beam level",
                "Sqm",
                "2200",
                "540.00",
            ),
            (
                "1.17",
                "Terrace brick bat coba waterproofing average 115mm thickness",
                "Sqm",
                "6800",
                "1280.00",
            ),
            (
                "1.18",
                "Elastomeric expansion joint treatment 50mm wide at seismic bay",
                "Rmt",
                "640",
                "2400.00",
            ),
            (
                "1.19",
                "Plinth protection M20 PCC apron 1.2m wide around building perimeter",
                "Sqm",
                "1400",
                "1420.00",
            ),
            (
                "1.20",
                "Structural soil load-bearing plate and cube testing laboratory checks",
                "LS",
                "1",
                "1850000.00",
            ),
        ],
    ),
    (
        "STR",
        "Structural and RCC Work",
        [
            (
                "2.1",
                "RCC M30 grade (exact specified) in raft foundation slab 900mm thick",
                "Cum",
                "4200",
                "9600.00",
            ),
            (
                "2.2",
                "RCC M30 grade in basement retaining wall 350mm thick",
                "Cum",
                "1850",
                "10200.00",
            ),
            (
                "2.3",
                "RCC M35 grade high-strength columns from basement to 3rd floor",
                "Cum",
                "1600",
                "11400.00",
            ),
            (
                "2.4",
                "RCC M30 grade in upper floor beams, slabs, and shear walls",
                "Cum",
                "7400",
                "9800.00",
            ),
            (
                "2.5",
                "RCC M25 grade non-structural lintels, sills, and staircase waist slabs",
                "Cum",
                "620",
                "8600.00",
            ),
            (
                "2.6",
                "Supply and fabrication of Fe500D TMT reinforcement bar 10 mm diameter",
                "MT",
                "320",
                "76000.00",
            ),
            (
                "2.7",
                "Supply and fabrication of Fe500D TMT reinforcement bar 12 mm diameter",
                "MT",
                "480",
                "75500.00",
            ),
            (
                "2.8",
                "Supply and fabrication of Fe500D TMT reinforcement bar 16 mm diameter",
                "MT",
                "560",
                "75000.00",
            ),
            (
                "2.9",
                "Supply and fabrication of Fe500D TMT reinforcement bar 20 mm diameter",
                "MT",
                "640",
                "75200.00",
            ),
            (
                "2.10",
                "Supply and fabrication of Fe500D TMT reinforcement bar 25 mm diameter",
                "MT",
                "450",
                "75800.00",
            ),
            (
                "2.11",
                "Aluminium modular monolithic formwork for hospital tower floors",
                "Sqm",
                "46000",
                "820.00",
            ),
            (
                "2.12",
                "Marine plywood shuttering for curved ambulance canopy beams",
                "Sqm",
                "2400",
                "940.00",
            ),
            (
                "2.13",
                "Mechanical rebar coupler threading and splicing for 25 mm Fe500D bars",
                "Nos",
                "6400",
                "480.00",
            ),
            (
                "2.14",
                "Post-tensioned unbounded tendon stressing in 14m ICU long-span slab",
                "MT",
                "48",
                "185000.00",
            ),
            (
                "2.15",
                "Structural steel E250 roof truss for MRI/CT equipment plant deck",
                "MT",
                "135",
                "112000.00",
            ),
            (
                "2.16",
                "Epoxy chemical rebaring anchor 12 mm dia x 16 mm hole x 180 mm depth",
                "Nos",
                "2800",
                "620.00",
            ),
            (
                "2.17",
                "Epoxy chemical rebaring anchor 16 mm dia x 20 mm hole x 220 mm depth",
                "Nos",
                "1600",
                "840.00",
            ),
            (
                "2.18",
                "Lead shielding structural concrete 300mm wall in linear accelerator bunker",
                "Cum",
                "280",
                "24500.00",
            ),
            (
                "2.19",
                "Non-shrink high-strength precision grout under column base plates",
                "Cum",
                "24",
                "42000.00",
            ),
            (
                "2.20",
                "Ultrasonic pulse velocity & core strength structural NDT audit",
                "LS",
                "1",
                "1650000.00",
            ),
        ],
    ),
    (
        "ARC",
        "Architectural and Finishing Work",
        [
            (
                "3.1",
                "Seamless 2mm anti-static conductive vinyl flooring in Modular OTs",
                "Sqm",
                "2800",
                "3850.00",
            ),
            (
                "3.2",
                "Homogeneous heavy-duty 2mm antibacterial vinyl flooring in ICU & NICU",
                "Sqm",
                "4600",
                "2650.00",
            ),
            (
                "3.3",
                "Double-charged vitrified matte floor tiles 800x800mm in OPD corridors",
                "Sqm",
                "16500",
                "1780.00",
            ),
            (
                "3.4",
                "Anti-skid ceramic tile flooring & dado in patient washrooms",
                "Sqm",
                "6200",
                "1450.00",
            ),
            (
                "3.5",
                "Antimicrobial silver-ion elastomeric wall paint 2 coats over putty",
                "Sqm",
                "48000",
                "290.00",
            ),
            (
                "3.6",
                "SS-304 surgical scrub station wall cladding and hospital corner guards",
                "Rmt",
                "1900",
                "1950.00",
            ),
            (
                "3.7",
                "Fire-rated acoustic steel door 120 minutes FD120 (1500x2100mm) double leaf",
                "Nos",
                "48",
                "68000.00",
            ),
            (
                "3.8",
                "Fire-rated steel door 60 minutes FD60 (1200x2100mm) single leaf",
                "Nos",
                "95",
                "42000.00",
            ),
            (
                "3.9",
                "Hermetically sealed automatic sliding OT doors with vision panel",
                "Nos",
                "16",
                "285000.00",
            ),
            (
                "3.10",
                "Hospital powder-coated aluminium double-glazed curtain wall facade",
                "Sqm",
                "4200",
                "7600.00",
            ),
            (
                "3.11",
                "Micro-perforated antibacterial aluminium false ceiling in ICU wards",
                "Sqm",
                "8400",
                "2150.00",
            ),
            (
                "3.12",
                "Moisture-resistant calcium silicate ceiling in sterile corridors",
                "Sqm",
                "11200",
                "1480.00",
            ),
            (
                "3.13",
                "Modular cleanroom HPL laminated SS wall panels for 8 Operation Theatres",
                "Sqm",
                "2600",
                "6800.00",
            ),
            (
                "3.14",
                "Accessible stainless steel grab rails & tactile warning paving tiles",
                "Nos",
                "420",
                "3200.00",
            ),
            (
                "3.15",
                "Radiation-shielded 2.5mm lead-lined door assembly for CT/X-ray suite",
                "Nos",
                "8",
                "310000.00",
            ),
            (
                "3.16",
                "External weatherproof textured acrylic elastomeric facade coating",
                "Sqm",
                "15800",
                "460.00",
            ),
            (
                "3.17",
                "Flush phenolic compact laminate toilet cubicles for OPD waiting",
                "Nos",
                "84",
                "26500.00",
            ),
            (
                "3.18",
                "Granite counter tops with integrated SS sinks in diagnostic labs",
                "Rmt",
                "360",
                "8900.00",
            ),
            (
                "3.19",
                "Toughened laminated glass balustrade 12mm in atrium & stairwells",
                "Rmt",
                "480",
                "7400.00",
            ),
            (
                "3.20",
                "Hospital bilingual signage, tactile braille plates & wayfinding",
                "LS",
                "1",
                "2450000.00",
            ),
        ],
    ),
    (
        "ELC",
        "Electrical Installations",
        [
            (
                "4.1",
                "Supply & erection of 1600 kVA 11kV/433V dry-type copper-wound transformer",
                "Nos",
                "2",
                "3650000.00",
            ),
            (
                "4.2",
                "11 kV VCB Ring Main Unit (RMU) 4-way SF6 free indoor switchgear",
                "Nos",
                "1",
                "2450000.00",
            ),
            (
                "4.3",
                "Main LT PCC Panel 2500A 65kA compartmentalized copper busbar IP54",
                "Nos",
                "1",
                "4200000.00",
            ),
            (
                "4.4",
                "1000 kVA silent DG set acoustic enclosure with AMF auto-sync panel",
                "Nos",
                "2",
                "7850000.00",
            ),
            (
                "4.5",
                "Armoured XLPE copper cable 3.5C x 95 sqmm 1.1kV grade laid on tray",
                "Rmt",
                "1800",
                "2450.00",
            ),
            (
                "4.6",
                "Armoured XLPE copper cable 4C x 50 sqmm 1.1kV grade sub-main feeder",
                "Rmt",
                "3200",
                "1480.00",
            ),
            (
                "4.7",
                "Armoured XLPE copper cable 4C x 16 sqmm 1.1kV grade ward distribution",
                "Rmt",
                "5600",
                "680.00",
            ),
            (
                "4.8",
                "FRLS copper conductor point wiring 2.5 sqmm in GI heavy-duty conduit",
                "Pts",
                "4800",
                "1650.00",
            ),
            (
                "4.9",
                "FRLS copper conductor power socket wiring 4.0 sqmm for medical equipment",
                "Pts",
                "1950",
                "2450.00",
            ),
            (
                "4.10",
                "Hospital isolated power system (IPS) 10 kVA panel with IMD for OTs",
                "Nos",
                "8",
                "340000.00",
            ),
            (
                "4.11",
                "Online modular double-conversion UPS 160 kVA N+1 with VRLA battery bank",
                "Nos",
                "2",
                "2950000.00",
            ),
            (
                "4.12",
                "Supply and installation of LED lighting fixtures cleanroom recessed 36W",
                "Nos",
                "2600",
                "3850.00",
            ),
            (
                "4.13",
                "Emergency maintained battery-backed LED exit signage & egress lights",
                "Nos",
                "380",
                "4200.00",
            ),
            (
                "4.14",
                "Maintenance-free chemical copper plate earthing pit (600x600x3.15mm)",
                "Nos",
                "36",
                "18500.00",
            ),
            (
                "4.15",
                "Lightning protection ESE early streamer arrestor system IS/IEC 62305",
                "Sets",
                "4",
                "285000.00",
            ),
            (
                "4.16",
                "Perforated galvanized steel cable tray 450mm wide heavy gauge",
                "Rmt",
                "2400",
                "1250.00",
            ),
            (
                "4.17",
                "APFC harmonic-detuned capacitor bank panel 600 kVAR",
                "Nos",
                "2",
                "840000.00",
            ),
            (
                "4.18",
                "Floor-mounted sub-distribution DBs with RCBO 30mA earth leakage",
                "Nos",
                "96",
                "34500.00",
            ),
            (
                "4.19",
                "Rooftop grid-tied 150 kWp solar PV array with net-metering inverter",
                "LS",
                "1",
                "6900000.00",
            ),
            (
                "4.20",
                "Harmonic audit, earth resistance megger test & CEIG approval charges",
                "LS",
                "1",
                "1150000.00",
            ),
        ],
    ),
    (
        "PLM",
        "Plumbing and Sanitary Systems",
        [
            (
                "5.1",
                "Concealed CPVC SDR-11 cold/hot water pipe 25 mm diameter",
                "Rmt",
                "6400",
                "420.00",
            ),
            (
                "5.2",
                "Riser CPVC SDR-11 distribution header pipe 50 mm diameter",
                "Rmt",
                "1950",
                "1180.00",
            ),
            (
                "5.3",
                "Main pump-room UPVC Sch-80 header pipe 100 mm diameter",
                "Rmt",
                "840",
                "2450.00",
            ),
            (
                "5.4",
                "Centrifugally cast CI hubless SWR drainage pipe 150 mm diameter",
                "Rmt",
                "2200",
                "2100.00",
            ),
            (
                "5.5",
                "Hospital wall-hung WC with sensor flush valve & antimicrobial seat",
                "Nos",
                "185",
                "24500.00",
            ),
            (
                "5.6",
                "Elbow-operated clinical handwash basin with laminar aerator",
                "Nos",
                "220",
                "16800.00",
            ),
            (
                "5.7",
                "Variable-speed triplex hydro-pneumatic domestic water booster 450 LPM",
                "Sets",
                "2",
                "1250000.00",
            ),
            (
                "5.8",
                "Medical-grade RO + UV water purification plant 5000 LPH for CSSD/Dialysis",
                "Sets",
                "1",
                "2850000.00",
            ),
            (
                "5.9",
                "Solar + heat pump central hot water generation 12000 LPD insulated tank",
                "Sets",
                "1",
                "2650000.00",
            ),
            (
                "5.10",
                "Submersible sewage dewatering pumps 300 LPM in basement sump",
                "Nos",
                "6",
                "145000.00",
            ),
            (
                "5.11",
                "Acid-resistant PP-R chemical effluent drain pipeline in pathology labs",
                "Rmt",
                "780",
                "1650.00",
            ),
            (
                "5.12",
                "Rainwater harvesting storm filtration & 150 KL underground storage",
                "LS",
                "1",
                "2200000.00",
            ),
            (
                "5.13",
                "SS-316L sluice sink with macerator bedpan washer plumbing hookup",
                "Nos",
                "24",
                "135000.00",
            ),
            (
                "5.14",
                "Greasy waste oil separator chamber for hospital dietary kitchen",
                "Nos",
                "2",
                "320000.00",
            ),
            (
                "5.15",
                "Hydrostatic pressure testing & potable chlorination commissioning",
                "LS",
                "1",
                "850000.00",
            ),
        ],
    ),
    (
        "HVC",
        "HVAC Systems",
        [
            (
                "6.1",
                "Water-cooled magnetic bearing centrifugal chiller 450 TR AHRI certified",
                "Nos",
                "2",
                "11500000.00",
            ),
            (
                "6.2",
                "Induced-draft FRP cooling tower 500 TR capacity with VFD fan",
                "Nos",
                "2",
                "2450000.00",
            ),
            (
                "6.3",
                "Chilled water insulated MS pipe 150 mm dia with 50mm nitrile rubber",
                "Rmt",
                "1100",
                "3850.00",
            ),
            ("6.4", "Chilled water insulated MS branch pipe 100 mm dia", "Rmt", "1650", "2750.00"),
            (
                "6.5",
                "Hygienic double-skin laminar AHU 12000 CFM with HEPA H14 for OTs",
                "Nos",
                "8",
                "1850000.00",
            ),
            (
                "6.6",
                "Double-skin floor AHU 18000 CFM with MERV-14 + UVGI coil disinfection",
                "Nos",
                "12",
                "1150000.00",
            ),
            (
                "6.7",
                "Variable Refrigerant Flow (VRF) backup cooling 160 HP for ICU isolation",
                "HP",
                "160",
                "38500.00",
            ),
            (
                "6.8",
                "Galvanized 22G/24G acoustic-lined GI rectangular HVAC ducting",
                "Sqm",
                "14500",
                "1420.00",
            ),
            (
                "6.9",
                "Negative-pressure HEPA exhaust fan 4000 CFM for airborne isolation ward",
                "Nos",
                "6",
                "345000.00",
            ),
            (
                "6.10",
                "Staircase & liftwell smoke pressurization axial fan 25000 CFM",
                "Nos",
                "6",
                "410000.00",
            ),
            (
                "6.11",
                "Primary/secondary chilled water pump 650 GPM with VFD automation",
                "Nos",
                "6",
                "520000.00",
            ),
            (
                "6.12",
                "Motorized fire & smoke dampers UL 555S rated in shaft crossings",
                "Nos",
                "160",
                "24500.00",
            ),
            (
                "6.13",
                "BACnet open-protocol HVAC Building Management System (BMS) controllers",
                "LS",
                "1",
                "4850000.00",
            ),
            (
                "6.14",
                "Cleanroom differential pressure gauge & particle counter validation",
                "Nos",
                "16",
                "95000.00",
            ),
            (
                "6.15",
                "HVAC seasonal balancing, ASHRAE 170 airflow & OT ISO-5 commissioning",
                "LS",
                "1",
                "2100000.00",
            ),
        ],
    ),
    (
        "FIR",
        "Fire Protection Systems",
        [
            (
                "7.1",
                "Main electric fire hydrant pump 2850 LPM @ 88m head UL/FM listed",
                "Nos",
                "2",
                "1180000.00",
            ),
            (
                "7.2",
                "Diesel engine standby fire pump 2850 LPM @ 88m head with controller",
                "Nos",
                "1",
                "1450000.00",
            ),
            (
                "7.3",
                "Jockey pressurization pump 180 LPM @ 88m head automatic",
                "Nos",
                "2",
                "195000.00",
            ),
            (
                "7.4",
                "MS heavy-class 'C' fire hydrant riser pipe 150 mm diameter",
                "Rmt",
                "1450",
                "2850.00",
            ),
            (
                "7.5",
                "MS heavy-class 'C' sprinkler distribution pipe 100 mm diameter",
                "Rmt",
                "2400",
                "2100.00",
            ),
            (
                "7.6",
                "Quick-response UL-listed pendent/upright glass bulb sprinklers 68C",
                "Nos",
                "2800",
                "680.00",
            ),
            (
                "7.7",
                "External courtyard two-way fire hydrant post with 15m RRL hose reel",
                "Nos",
                "18",
                "34500.00",
            ),
            (
                "7.8",
                "Clean-agent Novec-1230 gas suppression for MRI/Server/PCC rooms",
                "Sets",
                "4",
                "1650000.00",
            ),
            (
                "7.9",
                "Intelligent addressable multi-loop fire alarm control panel + 1400 detectors",
                "LS",
                "1",
                "5400000.00",
            ),
            (
                "7.10",
                "Fire drill, pump curve testing & statutory Fire NOC commissioning",
                "LS",
                "1",
                "1150000.00",
            ),
        ],
    ),
    (
        "MED",
        "Medical Gas and Specialized Hospital Systems",
        [
            (
                "8.1",
                "Medical-grade liquid oxygen (LMO) VIE tank 13 KL + dual vaporizers",
                "Sets",
                "1",
                "6850000.00",
            ),
            (
                "8.2",
                "Degreased medical copper pipeline EN 13348 28 mm O2/Vacuum riser",
                "Rmt",
                "2200",
                "2450.00",
            ),
            (
                "8.3",
                "Degreased medical copper pipeline EN 13348 15 mm ward branch drop",
                "Rmt",
                "4800",
                "1450.00",
            ),
            (
                "8.4",
                "Duplex oil-free medical air & triplex vacuum plant with bacterial filter",
                "Sets",
                "2",
                "3450000.00",
            ),
            (
                "8.5",
                "Zone valve box 4-gas isolation cabinet with digital line gauges",
                "Nos",
                "38",
                "84000.00",
            ),
            (
                "8.6",
                "Master & area digital medical gas alarm panel NFPA 99 compliant",
                "Nos",
                "24",
                "115000.00",
            ),
            (
                "8.7",
                "ICU motorized ceiling-suspended dual-arm surgical medical pendants",
                "Nos",
                "42",
                "365000.00",
            ),
            (
                "8.8",
                "Bedhead medical gas + electrical trunking console for 200 ward beds",
                "Nos",
                "200",
                "48000.00",
            ),
            (
                "8.9",
                "IP-based VoIP nurse call system with code-blue bedside & duty console",
                "Sets",
                "200",
                "29500.00",
            ),
            (
                "8.10",
                "MGPS nitrous purge, silver-brazing X-ray, purity & pressure testing",
                "LS",
                "1",
                "1850000.00",
            ),
        ],
    ),
    (
        "LFT",
        "Lifts and Vertical Transportation",
        [
            (
                "9.1",
                "26-passenger hospital bed elevator (1600 kg, 1.75 m/s, SS-304)",
                "Nos",
                "4",
                "4850000.00",
            ),
            (
                "9.2",
                "20-passenger stretcher trauma elevator with fireman control",
                "Nos",
                "2",
                "4250000.00",
            ),
            (
                "9.3",
                "15-passenger OPD passenger gearless MRL elevator (1.5 m/s)",
                "Nos",
                "4",
                "3150000.00",
            ),
            (
                "9.4",
                "Clean & dirty CSSD hydraulic dumbwaiter 250 kg SS cabin",
                "Nos",
                "2",
                "1150000.00",
            ),
            (
                "9.5",
                "Automatic Rescue Device (ARD) battery emergency floor levelling",
                "Nos",
                "10",
                "210000.00",
            ),
            (
                "9.6",
                "Card-reader restricted VIP/ICU infection-isolation priority dispatch",
                "Sets",
                "6",
                "185000.00",
            ),
            (
                "9.7",
                "Anti-microbial copper-alloy hall call buttons & braille floor displays",
                "Sets",
                "48",
                "32000.00",
            ),
            (
                "9.8",
                "Group destination-control elevator traffic dispatch software",
                "LS",
                "1",
                "1450000.00",
            ),
            (
                "9.9",
                "Seismic counter-weight bracket & shaft pit buffer certification",
                "Nos",
                "10",
                "95000.00",
            ),
            (
                "9.10",
                "24-month defect liability lift preventive telemetry commissioning",
                "LS",
                "1",
                "980000.00",
            ),
        ],
    ),
    (
        "EXT",
        "External Infrastructure and Landscaping",
        [
            (
                "10.1",
                "Pre-fabricated 250 KLD MBBR Sewage Treatment Plant with UV reuse",
                "Sets",
                "1",
                "7850000.00",
            ),
            (
                "10.2",
                "60mm M40 interlocking concrete block ambulance driveway paving",
                "Sqm",
                "6800",
                "1150.00",
            ),
            (
                "10.3",
                "Solar-hybrid LED street lighting poles 9m GI octagonal",
                "Nos",
                "45",
                "54000.00",
            ),
            (
                "10.4",
                "RCC storm water drain 600x750mm with heavy-duty CI grating",
                "Rmt",
                "1150",
                "3850.00",
            ),
            (
                "10.5",
                "Compound perimeter masonry wall 2.4m high with security concertina",
                "Rmt",
                "820",
                "6200.00",
            ),
            (
                "10.6",
                "Covered ambulance & emergency triage porte-cochere steel shed",
                "Sqm",
                "420",
                "9200.00",
            ),
            (
                "10.7",
                "Segregated biomedical waste storage room with HEPA exhaust & wash",
                "LS",
                "1",
                "1850000.00",
            ),
            (
                "10.8",
                "Automated boom barriers, campus CCTV ANPR & security gatehouse",
                "LS",
                "1",
                "2650000.00",
            ),
            (
                "10.9",
                "Soft landscaping, medicinal garden, drip irrigation & oxygen lawn",
                "Sqm",
                "4200",
                "680.00",
            ),
            (
                "10.10",
                "External utility corridor, trench ducts & campus as-built handover",
                "LS",
                "1",
                "163951250.00",
            ),
        ],
    ),
]


def build_employer_items() -> list[dict[str, Any]]:
    """Return 150 employer BOQ items reconciling cleanly to exact Decimal INR 1,20,00,00,000.00."""
    items: list[dict[str, Any]] = []
    running_total = Decimal("0.00")
    for idx_d, (prefix, discipline, rows) in enumerate(DISCIPLINE_TEMPLATES, start=1):
        for item_no, desc, unit, qty_str, rate_str in rows:
            qty = Decimal(qty_str)
            rate = Decimal(rate_str)
            amount = (qty * rate).quantize(Decimal("0.01"))
            items.append(
                {
                    "boq_seq": len(items) + 1,
                    "section_code": f"{idx_d}.0",
                    "section_title": discipline,
                    "item_number": item_no,
                    "code": f"{prefix}-{len(items) + 1:03d}",
                    "description": desc,
                    "unit": unit,
                    "quantity": qty,
                    "estimated_rate": rate,
                    "estimated_amount": amount,
                }
            )
            running_total += amount

    # Reconcile final item 10.10 cleanly so total == exact Decimal('1200000000.00')
    diff = ESTIMATED_BUDGET - running_total
    last = items[-1]
    last["estimated_rate"] = (last["estimated_rate"] + diff).quantize(Decimal("0.01"))
    last["estimated_amount"] = (last["quantity"] * last["estimated_rate"]).quantize(Decimal("0.01"))
    total_check = sum((i["estimated_amount"] for i in items), Decimal("0.00"))
    if total_check != ESTIMATED_BUDGET:
        raise AssertionError(f"Employer BOQ failed ₹120 Cr reconciliation: {total_check}")
    if len(items) != 150:
        raise AssertionError(f"Expected 150 work items, got {len(items)}")
    return items


EQUIPMENT_REQUIREMENTS: list[dict[str, Any]] = [
    {
        "name": "Hydraulic Excavator (1.2 cum bucket)",
        "min_quantity": 3,
        "min_capacity": "1.2 cum",
        "max_age_years": 5,
        "ownership": "Owned or valid lease",
    },
    {
        "name": "Tower Crane (50m jib)",
        "min_quantity": 2,
        "min_capacity": "8 MT",
        "max_age_years": 7,
        "ownership": "Owned or leased",
    },
    {
        "name": "Computerized Concrete Batching Plant",
        "min_quantity": 2,
        "min_capacity": "60 cum/hr",
        "max_age_years": 5,
        "ownership": "Dedicated on-site / valid lease",
    },
    {
        "name": "High-Pressure Concrete Boom Pump",
        "min_quantity": 3,
        "min_capacity": "45 cum/hr",
        "max_age_years": 5,
        "ownership": "Owned or leased",
    },
    {
        "name": "Transit Concrete Mixer",
        "min_quantity": 6,
        "min_capacity": "6 cum",
        "max_age_years": 6,
        "ownership": "Owned or leased",
    },
    {
        "name": "Silent Diesel Generator Set (Site Power)",
        "min_quantity": 2,
        "min_capacity": "250 kVA",
        "max_age_years": 5,
        "ownership": "Owned or leased",
    },
    {
        "name": "Water Tanker with Sprinkler",
        "min_quantity": 3,
        "min_capacity": "10000 litres",
        "max_age_years": 7,
        "ownership": "Owned or leased",
    },
    {
        "name": "Twin-Cage Passenger & Material Hoist",
        "min_quantity": 2,
        "min_capacity": "2000 kg",
        "max_age_years": 5,
        "ownership": "Owned or leased",
    },
    {
        "name": "Vibratory Soil Compactor",
        "min_quantity": 2,
        "min_capacity": "10 MT",
        "max_age_years": 6,
        "ownership": "Owned or leased",
    },
    {
        "name": "Inverter TIG / Arc Welding Machine",
        "min_quantity": 10,
        "min_capacity": "400 Amp",
        "max_age_years": 5,
        "ownership": "Owned",
    },
    {
        "name": "On-Site Concrete Cube CTM & NDT Testing Kit",
        "min_quantity": 1,
        "min_capacity": "2000 kN",
        "max_age_years": 5,
        "ownership": "NABL-calibrated",
    },
    {
        "name": "Cuplock Modular Steel Scaffolding System",
        "min_quantity": 12000,
        "min_capacity": "12000 sqm",
        "max_age_years": 6,
        "ownership": "Owned or leased",
    },
]

PERSONNEL_REQUIREMENTS: list[dict[str, Any]] = [
    {
        "role": "Project Manager",
        "required_count": 1,
        "education": "B.Tech / B.E. Civil Engineering",
        "min_years": 15,
        "alt": "M.Tech Construction Mgmt with 12 yrs experience",
    },
    {
        "role": "Construction Manager",
        "required_count": 1,
        "education": "B.Tech Civil Engineering",
        "min_years": 12,
        "alt": "NICMAR PGDM with 10 yrs hospital experience",
    },
    {
        "role": "Structural Engineer",
        "required_count": 1,
        "education": "M.Tech Structural Engineering",
        "min_years": 8,
        "alt": "B.Tech Civil with 12 yrs RCC design",
    },
    {
        "role": "Site Civil Engineer",
        "required_count": 4,
        "education": "B.Tech / Diploma Civil",
        "min_years": 5,
        "alt": "Diploma Civil with 8 yrs experience",
    },
    {
        "role": "Electrical Engineer",
        "required_count": 2,
        "education": "B.Tech Electrical Engineering",
        "min_years": 8,
        "alt": "Diploma Electrical with 12 yrs HT/DG",
    },
    {
        "role": "HVAC Engineer",
        "required_count": 1,
        "education": "B.Tech Mechanical Engineering",
        "min_years": 8,
        "alt": "Certified cleanroom HVAC specialist 10 yrs",
    },
    {
        "role": "Quality Control Engineer",
        "required_count": 2,
        "education": "B.Tech Civil Engineering",
        "min_years": 7,
        "alt": "M.Tech Materials with 5 yrs QA/QC",
    },
    {
        "role": "Safety Engineer",
        "required_count": 2,
        "education": "Degree/Diploma + Industrial Safety (RLI)",
        "min_years": 6,
        "alt": "NEBOSH IGC with 8 yrs safety",
    },
    {
        "role": "Planning Engineer",
        "required_count": 1,
        "education": "B.Tech Civil + Primavera P6",
        "min_years": 7,
        "alt": "MBA Infrastructure with 6 yrs planning",
    },
    {
        "role": "Procurement & Billing Engineer",
        "required_count": 2,
        "education": "B.Tech Civil / QS",
        "min_years": 6,
        "alt": "RICS Quantity Surveyor 5 yrs",
    },
]

MANDATORY_DOCUMENTS: list[str] = [
    "Synthetic Company Registration Certificate",
    "Synthetic Tax Registration Certificate",
    "Audited Financial Statements (5 Years Synthetic)",
    "Bid Security Guarantee (INR 1.20 Crore Synthetic)",
    "Similar Work Completion Certificates",
    "Equipment Ownership / Lease Undertakings",
    "Key Personnel CV & Qualification Declarations",
    "HT Electrical & MGPS Technical Licenses",
    "Signed Synthetic Anti-Collusion Declaration",
    "Project Quality Assurance Plan (QAP)",
    "Site EHS Safety Management Plan",
    "Construction Methodology & Mobilization Schedule",
]

CONTRACTOR_PROFILES: list[dict[str, Any]] = [
    {
        "folder": "A_vertex_infraworks",
        "id_code": "CTR-SYN-A",
        "name": "Vertex InfraWorks Ltd (Synthetic)",
        "target_quote": Decimal("1184000000.00"),  # ₹118.40 Cr
        "duration_months": 24,
        "tax_inclusion": "included",
        "gst_pct": Decimal("18"),
        "turnover_peak": Decimal("2250000000.00"),  # ₹225 Cr >= ₹180 Cr
        "fin_resources": Decimal("320000000.00"),  # ₹32 Cr >= ₹24 Cr
        "bid_cap_A": Decimal("2100000000.00"),  # ₹210 Cr
        "bid_cap_B": Decimal("450000000.00"),  # ₹45 Cr -> Cap = 795 Cr > 118.4 Cr
        "experience_option": "Option B satisfied (1 hospital INR 96 Cr in 2023)",
        "intended_behavior": "Balanced compliant benchmark",
    },
    {
        "folder": "B_apexbuild_engineering",
        "id_code": "CTR-SYN-B",
        "name": "ApexBuild Engineering Pvt Ltd (Synthetic)",
        "target_quote": Decimal("1048000000.00"),  # ₹104.80 Cr
        "duration_months": 22,
        "tax_inclusion": "excluded",
        "gst_pct": Decimal("18"),
        "turnover_peak": Decimal("1400000000.00"),  # ₹140 Cr < ₹180 Cr (Fail)
        "fin_resources": Decimal("190000000.00"),  # ₹19 Cr < ₹24 Cr (Fail)
        "bid_cap_A": Decimal("750000000.00"),  # ₹75 Cr
        "bid_cap_B": Decimal("2050000000.00"),  # ₹205 Cr -> Cap = 95 Cr < 104.8 Cr (Fail!)
        "experience_option": "Fails both Option A & Option B (max project INR 35 Cr)",
        "intended_behavior": (
            "Low-price trap: exclusions, grade & rebar mismatches, arithmetic bugs, missing docs"
        ),
    },
    {
        "folder": "C_meridian_construction",
        "id_code": "CTR-SYN-C",
        "name": "Meridian Construction Systems (Synthetic)",
        "target_quote": Decimal("1276000000.00"),  # ₹127.60 Cr
        "duration_months": 20,
        "tax_inclusion": "included",
        "gst_pct": Decimal("18"),
        "turnover_peak": Decimal("2850000000.00"),  # ₹285 Cr >= ₹180 Cr
        "fin_resources": Decimal("420000000.00"),  # ₹42 Cr >= ₹24 Cr
        "bid_cap_A": Decimal("2600000000.00"),  # ₹260 Cr
        "bid_cap_B": Decimal("600000000.00"),  # ₹60 Cr -> Cap = 980 Cr > 127.6 Cr
        "experience_option": "Option A satisfied (2 hospital/institutional INR 68 Cr & INR 72 Cr)",
        "intended_behavior": (
            "Strong compliance, faster 20-mo timeline, above-budget +6.33% & 15% advance ask"
        ),
    },
    {
        "folder": "D_terraspan_projects",
        "id_code": "CTR-SYN-D",
        "name": "TerraSpan Projects LLP (Synthetic)",
        "target_quote": Decimal("1142000000.00"),  # ₹114.20 Cr
        "duration_months": 28,
        "tax_inclusion": "excluded",
        "gst_pct": Decimal("18"),
        "turnover_peak": Decimal("1950000000.00"),  # ₹195 Cr >= ₹180 Cr
        "fin_resources": Decimal("160000000.00"),  # ₹16 Cr < ₹24 Cr (Fail)
        "bid_cap_A": Decimal("1150000000.00"),  # ₹115 Cr
        "bid_cap_B": Decimal("800000000.00"),  # ₹80 Cr -> Cap = 380 Cr
        "experience_option": "Out-of-window project (completed 2017 > 5-yr cutoff)",
        "intended_behavior": (
            "Partial scope, timeline overrun (28m), aged equipment, Safety Plan missing"
        ),
    },
    {
        "folder": "E_crestline_infrastructure",
        "id_code": "CTR-SYN-E",
        "name": "Crestline Infrastructure Corp (Synthetic)",
        "target_quote": Decimal("1215000000.00"),  # ₹121.50 Cr
        "duration_months": 24,
        "tax_inclusion": "unclear",
        "gst_pct": None,
        "turnover_peak": None,  # Missing turnover evidence for FY24-25
        "fin_resources": Decimal("260000000.00"),
        "bid_cap_A": Decimal("1800000000.00"),
        "bid_cap_B": None,  # Intentionally missing B -> Unknown AST output
        "experience_option": "Declared INR 98 Cr hospital but missing Completion Certificate",
        "intended_behavior": (
            "Ambiguous text, unclear tax, blank & explicit zero BOQ rates, Unknown formula"
        ),
    },
]
