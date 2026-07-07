"""
Phase 0 — Synthetic EPC document generator for the EPC-AI Project Intelligence Platform.

Generates 7 realistic project documents used by the RAG + Compliance agents:
  data/specs/DC-SPEC-UPS-001.pdf
  data/specs/DC-SPEC-GENERATOR-001.pdf
  data/submittals/SUBMITTAL-UPS-Eaton-9395.pdf      (DELIBERATE deviations)
  data/submittals/SUBMITTAL-GEN-Cummins-C2000.pdf   (fully compliant / PASS)
  data/schedules/PROJECT-SCHEDULE-Q1.xlsx
  data/rfi/RFI-LOG-2024.xlsx
  data/minutes/MEETING-MINUTES-003.pdf

Run:  py scripts/generate_data.py
Deps: reportlab, openpyxl, Faker
"""
from __future__ import annotations

import os
from datetime import date, timedelta

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from faker import Faker

# --------------------------------------------------------------------------- #
# Shared project constants
# --------------------------------------------------------------------------- #
PROJECT = "DC Mumbai Phase 1"
CLIENT = "Reliance Data Infrastructure"
CONSULTANT = "Jacobs Engineering"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

BRAND = colors.HexColor("#0B3D6E")     # deep engineering blue
BRAND_LIGHT = colors.HexColor("#E8EEF5")
GREY = colors.HexColor("#6B7280")
CRIT = colors.HexColor("#B91C1C")

Faker.seed(4242)
fake = Faker("en_IN")


def path(*parts: str) -> str:
    p = os.path.join(DATA, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


# --------------------------------------------------------------------------- #
# PDF helpers (reportlab)
# --------------------------------------------------------------------------- #
def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("DocTitle", parent=ss["Title"], fontSize=17,
                          textColor=BRAND, spaceAfter=2, leading=20))
    ss.add(ParagraphStyle("DocSub", parent=ss["Normal"], fontSize=9.5,
                          textColor=GREY, spaceAfter=2))
    ss.add(ParagraphStyle("H2", parent=ss["Heading2"], fontSize=12,
                          textColor=BRAND, spaceBefore=12, spaceAfter=5, leading=14))
    ss.add(ParagraphStyle("Body", parent=ss["Normal"], fontSize=9.5,
                          leading=13, alignment=TA_LEFT, spaceAfter=4))
    ss.add(ParagraphStyle("Cell", parent=ss["Normal"], fontSize=8.5, leading=11))
    ss.add(ParagraphStyle("CellB", parent=ss["Normal"], fontSize=8.5,
                          leading=11, fontName="Helvetica-Bold"))
    ss.add(ParagraphStyle("Small", parent=ss["Normal"], fontSize=8,
                          textColor=GREY, leading=10))
    return ss


SS = _styles()


def _header_footer(canvas, doc):
    canvas.saveState()
    w, h = A4
    # top brand band
    canvas.setFillColor(BRAND)
    canvas.rect(0, h - 14 * mm, w, 14 * mm, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 10)
    canvas.drawString(18 * mm, h - 9 * mm, CLIENT.upper())
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(w - 18 * mm, h - 9 * mm, f"{PROJECT}  ·  Consultant: {CONSULTANT}")
    # footer
    canvas.setStrokeColor(BRAND_LIGHT)
    canvas.setLineWidth(0.7)
    canvas.line(18 * mm, 14 * mm, w - 18 * mm, 14 * mm)
    canvas.setFillColor(GREY)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(18 * mm, 9 * mm,
                      "CONFIDENTIAL — For project use only. Reworded from public IEC / Uptime Institute references.")
    canvas.drawRightString(w - 18 * mm, 9 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(filepath: str, flow: list):
    doc = SimpleDocTemplate(
        filepath, pagesize=A4,
        topMargin=20 * mm, bottomMargin=18 * mm,
        leftMargin=18 * mm, rightMargin=18 * mm,
        title=os.path.basename(filepath), author=CONSULTANT,
    )
    doc.build(flow, onFirstPage=_header_footer, onLaterPages=_header_footer)


def title_block(doc_no: str, title: str, meta_rows: list[tuple[str, str]]):
    flow = [
        Paragraph(title, SS["DocTitle"]),
        Paragraph(f"Document No: <b>{doc_no}</b>", SS["DocSub"]),
        Spacer(1, 4),
        HRFlowable(width="100%", thickness=1.1, color=BRAND, spaceAfter=8),
    ]
    data = [[Paragraph(f"<b>{k}</b>", SS["Cell"]), Paragraph(v, SS["Cell"])] for k, v in meta_rows]
    t = Table(data, colWidths=[38 * mm, 136 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), BRAND_LIGHT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.white),
    ]))
    flow += [t, Spacer(1, 8)]
    return flow


def spec_table(rows: list[list[str]], col_widths, header=("Parameter", "Requirement", "Reference")):
    data = [[Paragraph(f"<b>{h}</b>", SS["CellB"]) for h in header]]
    for r in rows:
        data.append([Paragraph(str(c), SS["Cell"]) for c in r])
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C7D2DE")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


# --------------------------------------------------------------------------- #
# 1. UPS Specification — DC-SPEC-UPS-001.pdf
# --------------------------------------------------------------------------- #
def gen_ups_spec():
    fp = path("specs", "DC-SPEC-UPS-001.pdf")
    flow = title_block(
        "DC-SPEC-UPS-001",
        "Technical Specification — Uninterruptible Power Supply (UPS)",
        [
            ("Project", PROJECT),
            ("Client", CLIENT),
            ("Consultant", CONSULTANT),
            ("Discipline", "Electrical"),
            ("Revision", "Rev 2.0 — Issued for Construction"),
            ("Date", "08 January 2024"),
        ],
    )
    flow += [
        Paragraph("1.  Scope", SS["H2"]),
        Paragraph(
            "This specification defines the minimum technical, performance and quality requirements "
            "for the static Uninterruptible Power Supply (UPS) units serving the critical IT load of "
            f"{PROJECT}. Any vendor submittal shall be assessed for compliance against every clause "
            "below. Deviations must be explicitly declared and approved in writing by "
            f"{CONSULTANT} prior to procurement.", SS["Body"]),
        Paragraph(
            "The UPS system forms part of the essential electrical supply to the white-space IT halls "
            "and shall maintain conditioned, continuous power to the critical bus under all normal, "
            "abnormal and maintenance conditions defined herein. Where a conflict arises between this "
            "document and a referenced standard, the more onerous requirement shall govern.", SS["Body"]),
        Paragraph(
            "1.1  This document covers the design, manufacture, factory testing, delivery, installation "
            "supervision, site testing, commissioning and warranty of the UPS system and its associated "
            "battery energy-storage system, static bypass, external maintenance bypass and monitoring "
            "interfaces. It is to be read in conjunction with the project single-line diagram, the "
            "electrical room general-arrangement drawings and the earthing specification.<br/>"
            "1.2  The scope includes all internal power, control and communication wiring, terminations, "
            "labelling and the manufacturer's standard commissioning by a factory-trained engineer.<br/>"
            "1.3  Items supplied by others but interfacing with the UPS — upstream switchgear, downstream "
            "distribution, the building management system (BMS) and the standby generator control — are "
            "identified at the relevant clauses so that interface responsibilities are unambiguous.<br/>"
            "1.4  The UPS shall serve a Tier III concurrently-maintainable topology. The design intent is "
            "that no single failure of a UPS module, battery string or static switch shall interrupt the "
            "critical load, and that any module may be isolated for maintenance without load interruption.", SS["Body"]),

        Paragraph("2.  Codes, Standards and References", SS["H2"]),
        Paragraph(
            "The UPS and all sub-assemblies shall comply with the latest editions of the standards listed "
            "below. Where an Indian Standard (IS) equivalent exists it shall additionally apply. In the "
            "event of conflict, the most onerous requirement governs.", SS["Body"]),
        spec_table([
            ["IEC 62040-1", "UPS — General and safety requirements", "Safety"],
            ["IEC 62040-2", "UPS — Electromagnetic compatibility (EMC)", "EMC"],
            ["IEC 62040-3", "UPS — Method of specifying performance and test", "Performance"],
            ["IEC 60146", "Semiconductor converters — general requirements", "Converter"],
            ["IEC 60896", "Stationary lead-acid / VRLA batteries", "Battery"],
            ["IEC 61000", "EMC — emission and immunity limits", "EMC"],
            ["Uptime Institute", "Tier III concurrently-maintainable topology", "Availability"],
            ["IS 732 / IS 8437", "Wiring installation & converter safety (India)", "Local"],
        ], [34 * mm, 104 * mm, 36 * mm], header=("Standard", "Title / Subject", "Category")),
        Paragraph(
            "2.1  Compliance shall be demonstrated by type-test certificates from an ILAC-accredited "
            "laboratory. Self-certification is not acceptable for the safety and performance standards.<br/>"
            "2.2  The classification of the UPS to IEC 62040-3 shall be VFI-SS-111 (Voltage and Frequency "
            "Independent output; normal-mode transfer classification SS; output waveform classifications "
            "111 for normal, stored-energy and bypass modes).", SS["Body"]),

        Paragraph("3.  Definitions and Abbreviations", SS["H2"]),
        Paragraph(
            "3.1  <b>UPS</b> — Uninterruptible Power Supply. <b>VFI</b> — Voltage and Frequency "
            "Independent (double-conversion). <b>Autonomy / backup duration</b> — the time the UPS "
            "sustains the critical load from stored energy on loss of the rectifier input. <b>MTBF</b> — "
            "Mean Time Between Failures. <b>MTTR</b> — Mean Time To Repair. <b>THDi</b> / <b>THDv</b> — "
            "total harmonic distortion of input current / output voltage. <b>FAT</b> / <b>SAT</b> — "
            "factory / site acceptance test. <b>EOD</b> — end-of-discharge cell voltage.<br/>"
            "3.2  <b>Critical bus</b> — the protected busbar downstream of the UPS feeding the IT load. "
            "<b>Static bypass</b> — the solid-state path that transfers the load to raw mains on internal "
            "fault or overload. <b>Maintenance bypass</b> — the manual wrap-around isolator permitting "
            "complete de-energisation of the UPS for service without load interruption.", SS["Body"]),

        Paragraph("4.  Rated Performance Requirements", SS["H2"]),
        Paragraph(
            "The tabulated requirements below are mandatory. Every parameter is repeated and "
            "elaborated in the corresponding clause of Sections 5 to 18.", SS["Body"]),
        spec_table([
            ["Rated capacity", "1000 kVA (unity power factor, kVA = kW)", "Clause 5"],
            ["Topology", "True online double-conversion (VFI-SS-111)", "IEC 62040-3"],
            ["Standards compliance", "IEC 62040-3 Class 1 (VFI)", "Clause 6"],
            ["Overall efficiency", "&gt; 96% at 100% load (double-conversion mode)", "Clause 7"],
            ["Input voltage range", "380-415 V, 3-phase, 50 Hz", "Clause 8"],
            ["Reliability (MTBF)", "&gt; 200,000 hours", "Clause 10"],
            ["Backup / autonomy", "10 minutes at full rated load", "Clause 11"],
            ["Ingress protection", "IP42 (enclosure, front access)", "Clause 15"],
            ["Dimensions (W x D x H)", "800 x 600 x 1800 mm (max footprint)", "Clause 16"],
        ], [42 * mm, 96 * mm, 36 * mm]),

        Paragraph("5.  Rated Capacity and Load Rating", SS["H2"]),
        Paragraph(
            "5.1  The UPS module shall have a rated capacity of 1000 kVA at unity power factor, such "
            "that the kVA rating equals the kW rating (1000 kVA = 1000 kW). The unit shall deliver its "
            "full rated output continuously at an ambient temperature of 40 &deg;C without derating.<br/>"
            "5.2  The module shall sustain a 125% overload for 10 minutes and a 150% overload for one "
            "minute without transfer to static bypass.<br/>"
            "5.3  The offered capacity shall not be met by parallel aggregation of smaller frames unless "
            "the single-line arrangement is expressly approved by the consultant.<br/>"
            "5.4  The unit shall be capable of supplying 100% non-linear (crest factor up to 3:1) load "
            "at rated kVA without derating and without exceeding the output voltage distortion limits of "
            "Clause 9. The rated capacity of 1000 kVA shall be maintained for the full range of load "
            "power factors from 0.9 lagging to 0.9 leading.<br/>"
            "5.5  Rated capacity shall be verified at the factory acceptance test by application of a "
            "resistive/reactive load bank to 100% of the 1000 kVA rating, with all parameters recorded.", SS["Body"]),

        Paragraph("6.  Topology and Standards Compliance", SS["H2"]),
        Paragraph(
            "6.1  The UPS shall employ true online double-conversion topology (VFI-SS-111) providing "
            "continuous regeneration of the output waveform and isolating the critical load from all "
            "input mains disturbances.<br/>"
            "6.2  The unit shall be type-tested and certified to IEC 62040-3 Class 1 (VFI). "
            "Type-test certificates from an accredited laboratory shall accompany the submittal.<br/>"
            "6.3  Eco-mode and high-efficiency bypass operation, if offered, shall be selectable but "
            "shall not form the basis of compliance with the double-conversion performance clauses.<br/>"
            "6.4  The rectifier and inverter shall employ IGBT-based pulse-width-modulated converters. "
            "Thyristor-controlled rectifiers are not acceptable. The DC link shall be continuously "
            "regulated so that battery charging and inverter supply are decoupled.<br/>"
            "6.5  On loss of the rectifier input the transfer from mains-fed to battery-fed operation "
            "shall be seamless (zero break) with no interruption or phase shift visible to the load.", SS["Body"]),

        Paragraph("7.  Efficiency and Losses", SS["H2"]),
        Paragraph(
            "7.1  Overall unit efficiency in normal double-conversion mode shall exceed 96% at 100% "
            "rated load, measured in accordance with IEC 62040-3.<br/>"
            "7.2  Efficiency at 50% load shall not fall below 95%. The vendor shall provide a measured "
            "efficiency curve across the 25% to 100% load band.<br/>"
            "7.3  Eco / high-efficiency bypass modes, if offered, shall not be relied upon to meet the "
            "double-conversion efficiency figure of Clause 7.1.", SS["Body"]),
        Paragraph("The minimum double-conversion efficiency at each load point shall be:", SS["Body"]),
        spec_table([
            ["25% load", "&gt; 94.0 %", "Double-conversion"],
            ["50% load", "&gt; 95.0 %", "Double-conversion"],
            ["75% load", "&gt; 95.8 %", "Double-conversion"],
            ["100% load", "&gt; 96.0 %", "Double-conversion (governing)"],
        ], [40 * mm, 60 * mm, 74 * mm], header=("Load point", "Minimum efficiency", "Operating mode")),
        Paragraph(
            "7.4  Heat rejection to the electrical room shall be declared at 25%, 50%, 75% and 100% load "
            "so that the cooling design can be validated. The declared losses shall be consistent with "
            "the efficiency figures above.", SS["Body"]),

        Paragraph("8.  Input Characteristics", SS["H2"]),
        Paragraph(
            "8.1  The unit shall accept an input voltage window of 380-415 V (3-phase) without transfer "
            "to battery, at a rated input frequency of 50 Hz (+/- 2%).<br/>"
            "8.2  Input total harmonic distortion (THDi) shall not exceed 3% at full load, without "
            "reliance on external passive filters.<br/>"
            "8.3  Input power factor shall be not less than 0.99 at full load.<br/>"
            "8.4  The rectifier shall include a walk-in (soft-start) function ramping the input current "
            "over an adjustable 5 to 30 second period to limit the step load imposed on the upstream "
            "source, in particular the standby generator, on transfer.", SS["Body"]),
        spec_table([
            ["Rated input voltage", "380-415 V, 3-phase + N", "Clause 8.1"],
            ["Input voltage window", "&plusmn; 15% without battery transfer", "Clause 8.1"],
            ["Rated frequency", "50 Hz (&plusmn; 2%)", "Clause 8.1"],
            ["Input current THD (THDi)", "&lt; 3% at full load", "Clause 8.2"],
            ["Input power factor", "&ge; 0.99 at full load", "Clause 8.3"],
            ["Generator compatibility", "Walk-in 5-30 s adjustable", "Clause 8.4"],
        ], [46 * mm, 92 * mm, 36 * mm], header=("Input parameter", "Requirement", "Reference")),

        Paragraph("9.  Output Characteristics", SS["H2"]),
        Paragraph(
            "9.1  Rated output shall be 400 V, 3-phase four-wire, 50 Hz. Static output voltage regulation "
            "shall be within &plusmn; 1% for balanced load and &plusmn; 2% for 100% unbalanced load.<br/>"
            "9.2  Output voltage total harmonic distortion (THDv) shall not exceed 2% for a linear load "
            "and 3% for a reference non-linear load per IEC 62040-3.<br/>"
            "9.3  Dynamic output voltage deviation for a 0-100-0% step load shall remain within &plusmn; 5% "
            "and shall recover to within &plusmn; 1% within 20 ms.<br/>"
            "9.4  Output frequency shall track the bypass source within an adjustable slew-rate window "
            "(0.5-2 Hz/s) when synchronised, and shall be crystal-controlled to &plusmn; 0.05% when free "
            "running on battery.", SS["Body"]),

        Paragraph("10.  Reliability and MTBF", SS["H2"]),
        Paragraph(
            "10.1  The demonstrated Mean Time Between Failures (MTBF) of the complete UPS module shall "
            "exceed 200,000 hours, evidenced by the manufacturer's field reliability data.<br/>"
            "10.2  The reliability figure shall be for the complete module including its internal static "
            "switch, not the power module alone.<br/>"
            "10.3  Mean Time To Repair (MTTR) for a field-replaceable module shall not exceed 30 minutes.<br/>"
            "10.4  The vendor shall submit the reliability calculation basis (field population, service "
            "hours, failure count) supporting the declared MTBF of greater than 200,000 hours. Predicted "
            "MTBF by parts-count methods alone (e.g. MIL-HDBK-217) shall not be accepted in lieu of "
            "demonstrated field data.", SS["Body"]),

        PageBreak(),
        Paragraph("11.  Battery System, Backup Duration and Autonomy", SS["H2"]),
        Paragraph(
            "11.1  The required UPS backup duration is 10 minutes at full rated load. The UPS shall "
            "provide a guaranteed battery backup duration (autonomy) of not less than 10 minutes at full "
            "rated load. This minimum backup duration of 10 minutes at full load is mandatory and is the "
            "governing autonomy requirement for the UPS.<br/>"
            "11.2  The battery backup duration is the stored-energy time for which the UPS sustains the "
            "critical load on loss of mains before the standby generator assumes the load. The specified "
            "backup duration of 10 minutes at full load provides the required ride-through and "
            "generator-start margin for the facility.<br/>"
            "11.3  The 10-minute full-load backup duration shall be delivered to a 1.67 V/cell "
            "end-of-discharge voltage at 25 &deg;C, and the battery autonomy shall be verified at the "
            "factory acceptance test with a full-load discharge, the measured backup duration being "
            "recorded in the test report.<br/>"
            "11.4  The battery shall be sized with a design-life margin such that the end-of-life "
            "backup duration (autonomy) remains at or above the required 10 minutes at full rated "
            "load.", SS["Body"]),
        Paragraph(
            "11.5  Batteries shall be valve-regulated lead-acid (VRLA) of not less than 10-year design "
            "life per Eurobat, or lithium-iron-phosphate (LFP) with an integrated battery management "
            "system, at the vendor's option subject to consultant approval.<br/>"
            "11.6  The battery shall be arranged in independent parallel strings such that failure or "
            "isolation of one string does not reduce autonomy below the required 10 minutes at full load. "
            "Each string shall have its own protective device and disconnect.<br/>"
            "11.7  A temperature-compensated charger shall recharge the battery to 90% of rated capacity "
            "within 10 times the discharge time. Battery monitoring shall report string voltage, current, "
            "temperature and estimated remaining autonomy to the UPS display and the BMS.", SS["Body"]),

        Paragraph("12.  Static Bypass and Maintenance Bypass", SS["H2"]),
        Paragraph(
            "12.1  An integral static (solid-state) bypass shall transfer the load to the bypass source "
            "without break on inverter overload, over-temperature or internal fault, and shall retransfer "
            "automatically once normal conditions are restored.<br/>"
            "12.2  The static switch shall be continuously rated for the full 1000 kVA load and shall "
            "carry a 125% continuous / 1000% for 20 ms let-through for downstream fault clearance.<br/>"
            "12.3  A manual external maintenance bypass (make-before-break) shall permit the complete UPS, "
            "including the static switch, to be isolated and de-energised for service with the critical "
            "load supported from raw mains, without any interruption to the load.<br/>"
            "12.4  Bypass and inverter sources shall be continuously synchronised so that all transfers "
            "are seamless. Loss of synchronism shall be alarmed.", SS["Body"]),

        Paragraph("13.  Parallel Operation and Redundancy", SS["H2"]),
        Paragraph(
            "13.1  The UPS shall be capable of parallel operation for capacity or redundancy (up to at "
            "least 4 modules) with decentralised parallel logic such that no single module or "
            "communication bus failure disables the parallel system.<br/>"
            "13.2  In an N+1 redundant configuration the failure or isolation of any one module shall not "
            "interrupt or overload the critical bus. Load sharing between modules shall be within "
            "&plusmn; 5% at all load levels.<br/>"
            "13.3  The parallel architecture shall support concurrent maintainability consistent with the "
            "facility Tier III design intent.", SS["Body"]),

        Paragraph("14.  Controls, Monitoring and Communications", SS["H2"]),
        Paragraph(
            "14.1  The UPS shall provide a colour graphic display showing single-line mnemonic, all "
            "measured electrical parameters, active alarms and an event log of not less than 1000 "
            "time-stamped events.<br/>"
            "14.2  Communication interfaces shall include volt-free summary alarm contacts, Modbus TCP "
            "and SNMP over redundant Ethernet for integration with the BMS and DCIM. The UPS shall report "
            "load level, battery autonomy remaining, operating mode and all alarms.<br/>"
            "14.3  Firmware shall be field-upgradable by the manufacturer. Cyber-hardening (disabling of "
            "unused ports/services, role-based access) shall follow the manufacturer's secure-deployment "
            "guide.", SS["Body"]),

        Paragraph("15.  Environment and Ingress Protection", SS["H2"]),
        Paragraph(
            "15.1  The enclosure shall provide a minimum ingress protection rating of IP42 (enclosure, "
            "front access), suitable for a controlled electrical room environment.<br/>"
            "15.2  The unit shall operate continuously across 0-40 &deg;C ambient and up to 95% "
            "non-condensing relative humidity, at altitudes up to 1000 m without derating.<br/>"
            "15.3  Acoustic noise shall not exceed 72 dB(A) at 1 m at full load. Cooling shall be "
            "front-to-top forced air with redundant, hot-swappable fans.", SS["Body"]),
        spec_table([
            ["Ingress protection", "IP42 (enclosure, front access)", "Clause 15.1"],
            ["Operating temperature", "0 to 40 &deg;C (no derating)", "Clause 15.2"],
            ["Relative humidity", "&le; 95% non-condensing", "Clause 15.2"],
            ["Altitude", "&le; 1000 m without derating", "Clause 15.2"],
            ["Acoustic noise", "&le; 72 dB(A) at 1 m, full load", "Clause 15.3"],
            ["Storage temperature", "-20 to +45 &deg;C (unit); battery per maker", "Clause 15.2"],
        ], [46 * mm, 92 * mm, 36 * mm], header=("Environmental parameter", "Requirement", "Reference")),

        Paragraph("16.  Mechanical Construction and Dimensions", SS["H2"]),
        Paragraph(
            "16.1  Maximum permissible footprint per module is 800 (W) x 600 (D) x 1800 (H) mm to suit "
            "the allocated electrical room layout, with front access for maintenance.<br/>"
            "16.2  All service, component replacement and cable termination shall be achievable from the "
            "front of the unit; rear and side access shall not be required. A minimum front maintenance "
            "clearance shall be coordinated with the electrical room layout (refer to project RFIs).<br/>"
            "16.3  Cable entry shall be from the top or bottom as shown on the layout. The enclosure shall "
            "be floor-standing, of powder-coated sheet steel, RAL 7035, seismically restrained.", SS["Body"]),
        spec_table([
            ["Max footprint (W x D x H)", "800 x 600 x 1800 mm", "Clause 16.1"],
            ["Access", "Front access only", "Clause 16.2"],
            ["Cable entry", "Top or bottom (per layout)", "Clause 16.3"],
            ["Enclosure finish", "Powder-coated steel, RAL 7035", "Clause 16.3"],
            ["Weight (module, no battery)", "&le; 1400 kg (declared)", "Clause 16.3"],
            ["Seismic", "Restrained to project seismic zone", "Clause 16.3"],
        ], [50 * mm, 88 * mm, 36 * mm], header=("Mechanical parameter", "Requirement", "Reference")),

        Paragraph("17.  Electromagnetic Compatibility", SS["H2"]),
        Paragraph(
            "17.1  The UPS shall meet the emission and immunity requirements of IEC 62040-2 for Category "
            "C3 (industrial) equipment as a minimum.<br/>"
            "17.2  Conducted and radiated emissions shall not disturb adjacent IT and control equipment. "
            "Immunity to electrical fast transients, surges and electrostatic discharge shall be "
            "demonstrated by type test.", SS["Body"]),

        Paragraph("18.  Installation Requirements", SS["H2"]),
        Paragraph(
            "18.1  Installation shall follow the manufacturer's instructions, the project earthing "
            "specification and IS 732. The UPS earth shall be bonded to the electrical room earth bar "
            "with a conductor sized for the prospective fault current.<br/>"
            "18.2  The vendor shall provide setting-out and loading information for the plinth, cable "
            "schedules and torque values for all power terminations.<br/>"
            "18.3  The installing contractor shall verify environmental readiness (temperature, "
            "cleanliness, clearances) before energisation, and the manufacturer's engineer shall "
            "supervise first energisation and commissioning.", SS["Body"]),

        Paragraph("19.  Inspection and Testing (FAT / SAT)", SS["H2"]),
        Paragraph(
            "19.1  A witnessed factory acceptance test (FAT) shall be performed before dispatch, covering "
            "the parameters below. A site acceptance test (SAT) and integrated systems test (with the "
            "standby generator) shall be performed after installation.<br/>"
            "19.2  Any failure to meet a specified parameter shall be rectified and the affected test "
            "repeated. Test certificates shall be issued for record.", SS["Body"]),
        spec_table([
            ["Full-load / heat-run", "100% of 1000 kVA, thermal steady state", "FAT"],
            ["Efficiency measurement", "25 / 50 / 75 / 100% load points", "FAT"],
            ["Battery discharge", "10 min full-load autonomy verification", "FAT / SAT"],
            ["Transfer tests", "Mains-battery-bypass, seamless (zero break)", "FAT / SAT"],
            ["Step-load response", "0-100-0% dynamic deviation & recovery", "FAT"],
            ["Overload", "125% / 10 min and 150% / 1 min", "FAT"],
            ["Integrated systems test", "UPS + generator transfer, full sequence", "SAT"],
        ], [46 * mm, 92 * mm, 36 * mm], header=("Test", "Acceptance basis", "Stage")),

        Paragraph("20.  Spare Parts, Maintenance and Support", SS["H2"]),
        Paragraph(
            "20.1  The vendor shall list recommended two-year spares (fans, control cards, fuses) and "
            "confirm spare-part availability for not less than 10 years from commissioning.<br/>"
            "20.2  Preventive-maintenance intervals and a scope-of-work schedule shall be provided. A "
            "24x7 response with an on-site attendance target of not more than 8 hours shall be offered "
            "for the warranty period and any subsequent maintenance contract.<br/>"
            "20.3  The MTTR for a field-replaceable module shall not exceed 30 minutes (see Clause 10.3).", SS["Body"]),

        Paragraph("21.  Warranty", SS["H2"]),
        Paragraph(
            "21.1  The complete UPS shall carry a manufacturer's warranty of not less than 24 months from "
            "commissioning or 30 months from delivery, whichever expires first.<br/>"
            "21.2  Batteries shall carry the manufacturer's pro-rata warranty consistent with the declared "
            "design life. Warranty terms, exclusions and response times shall be stated in the submittal.", SS["Body"]),

        Paragraph("22.  Compliance and Documentation", SS["H2"]),
        Paragraph(
            "22.1  The vendor shall submit type-test certificates to IEC 62040-3, factory acceptance test "
            "(FAT) procedures, a dimensioned general-arrangement drawing, and a filled compliance "
            "statement addressing each clause of Section 4. Non-conformance to any Section 4 parameter "
            "shall be classified by the consultant as CRITICAL, MAJOR or MINOR at review.<br/>"
            "22.2  A deviation is CRITICAL where it reduces the delivered capacity, autonomy or safety "
            "below specification (for example an offered capacity below the specified 1000 kVA, or a "
            "declared efficiency below the specified greater-than-96%). MAJOR deviations affect "
            "performance or reliability margins; MINOR deviations are documentary or cosmetic.<br/>"
            "22.3  Submittals shall include: general-arrangement and single-line drawings, technical "
            "datasheets, efficiency and battery-runtime curves, the reliability basis for the declared "
            "MTBF, EMC and safety certificates, the ingress-protection statement, the FAT procedure and "
            "the clause-by-clause compliance statement. Any parameter left blank or stated as 'to be "
            "confirmed' shall be treated as non-compliant until evidenced.", SS["Body"]),

        Paragraph("Appendix A — Clause-by-Clause Compliance Matrix", SS["H2"]),
        Paragraph(
            "The vendor shall complete the matrix below, entering COMPLY, DEVIATE or NOTE against every "
            "requirement and cross-referencing the datasheet page evidencing the claim. A DEVIATE entry "
            "shall be accompanied by a written justification and the consultant's classification "
            "(CRITICAL / MAJOR / MINOR).", SS["Body"]),
        spec_table([
            ["A1", "Rated capacity 1000 kVA (kVA = kW)", "Clause 5"],
            ["A2", "True online double-conversion, VFI-SS-111", "Clause 6"],
            ["A3", "IEC 62040-3 Class 1 (VFI) type-tested", "Clause 6"],
            ["A4", "Overall efficiency &gt; 96% at 100% load", "Clause 7"],
            ["A5", "Input 380-415 V, 3-ph, 50 Hz; THDi &lt; 3%", "Clause 8"],
            ["A6", "Output 400 V; THDv &lt; 2% linear", "Clause 9"],
            ["A7", "Demonstrated MTBF &gt; 200,000 hours", "Clause 10"],
            ["A8", "Backup / autonomy 10 minutes at full load", "Clause 11"],
            ["A9", "Static + external maintenance bypass", "Clause 12"],
            ["A10", "Parallel N+1, load share &plusmn; 5%", "Clause 13"],
            ["A11", "Ingress protection IP42 (stated)", "Clause 15"],
            ["A12", "Footprint &le; 800 x 600 x 1800 mm", "Clause 16"],
        ], [16 * mm, 122 * mm, 36 * mm], header=("Ref", "Requirement", "Spec clause")),

        Paragraph("Appendix B — Battery Sizing and Autonomy Basis", SS["H2"]),
        Paragraph(
            "B1  The battery shall be sized to deliver the specified backup duration of 10 minutes at "
            "full rated load (1000 kW) to a 1.67 V/cell end-of-discharge at 25 &deg;C, with a design "
            "margin (typically 1.10-1.25) applied for ageing and temperature so that end-of-life "
            "autonomy remains at or above 10 minutes at full load.<br/>"
            "B2  The vendor shall submit the battery-sizing calculation showing: the constant-power "
            "discharge rate per cell, the number of cells per string, the number of parallel strings, "
            "the selected cell type and its published discharge tables, and the resulting autonomy at "
            "100%, 75% and 50% load. The calculation shall reconcile with the witnessed factory "
            "full-load discharge test.<br/>"
            "B3  Recharge time to 90% of rated capacity shall not exceed ten times the discharge time "
            "at the specified charge current. The charger shall be temperature-compensated and shall "
            "not exceed the cell manufacturer's ripple-current limits.<br/>"
            "B4  Each parallel string shall have an independent fused disconnect so that a single string "
            "fault does not reduce the delivered autonomy below the 10-minute full-load requirement. "
            "Battery monitoring shall report per-string voltage, current, temperature and the estimated "
            "remaining autonomy to the UPS display and the BMS.", SS["Body"]),

        Paragraph("Appendix C — Factory and Site Test Schedule", SS["H2"]),
        Paragraph(
            "C1  <b>Factory Acceptance Test (FAT).</b> The following tests shall be witnessed before "
            "dispatch: (a) visual and dimensional inspection against the approved general-arrangement "
            "drawing; (b) insulation-resistance and dielectric tests; (c) functional test of all "
            "controls, alarms and indications; (d) full-load heat run at 100% of 1000 kVA to thermal "
            "steady state; (e) efficiency measurement at 25%, 50%, 75% and 100% load; (f) input current "
            "distortion and power-factor measurement; (g) output voltage regulation and distortion for "
            "linear and reference non-linear load; (h) step-load response for 0-100-0% load; (i) "
            "overload test at 125% for 10 minutes and 150% for 1 minute; (j) transfer tests "
            "mains-to-battery, inverter-to-bypass and return, verified as seamless; and (k) a full-load "
            "battery-discharge test confirming the 10-minute autonomy.<br/>"
            "C2  <b>Site Acceptance Test (SAT).</b> After installation the following shall be witnessed: "
            "insulation tests, earth-continuity verification, functional and alarm tests, a load-bank "
            "test to full load, a site battery-discharge autonomy check, and confirmation of all BMS "
            "communications and volt-free signals.<br/>"
            "C3  <b>Integrated Systems Test (IST).</b> With the standby generator and the automatic "
            "transfer scheme, a simulated utility failure shall demonstrate the facility riding through "
            "on UPS stored energy, the generator starting and assuming load within its rated time, and "
            "the UPS retransfer, with all parameters logged. Any failed criterion shall be rectified and "
            "the affected test repeated in full.", SS["Body"]),

        Paragraph("Appendix D — Commissioning and Handover Checklist", SS["H2"]),
        Paragraph(
            "D1  Pre-energisation: environmental readiness confirmed (temperature, humidity, "
            "cleanliness), clearances verified against the layout, all power and control terminations "
            "checked and torqued to the vendor's values, earthing verified, and battery polarity and "
            "string voltages confirmed.<br/>"
            "D2  Energisation and functional checks: rectifier walk-in observed, DC-link and battery "
            "charging verified, inverter output within tolerance, static and maintenance bypass "
            "operation proven, and all display, event-log and communication functions confirmed.<br/>"
            "D3  Performance verification: load-bank test to full load, efficiency spot checks, "
            "battery-discharge autonomy check, and transfer tests repeated on site.<br/>"
            "D4  Documentation handover: as-built drawings, test certificates, the operation and "
            "maintenance manual, the spare-parts list, the warranty certificate and the maintenance "
            "schedule. Operator training shall be delivered and recorded before handover is accepted.", SS["Body"]),

        Paragraph("Appendix E — Interface and Signal Schedule", SS["H2"]),
        Paragraph(
            "The UPS shall provide, as a minimum, the monitored points and signals listed below to the "
            "building management system (BMS) and DCIM. Volt-free contacts shall be rated for the "
            "control voltage; network points shall be available over redundant Ethernet.", SS["Body"]),
        spec_table([
            ["UPS on / normal (double-conversion)", "Digital / network", "BMS"],
            ["On battery / mains fail", "Digital / network", "BMS + alarm"],
            ["On static bypass", "Digital / network", "BMS + alarm"],
            ["Low battery / autonomy remaining", "Analogue / network", "BMS + alarm"],
            ["Common fault / summary alarm", "Volt-free contact", "BMS"],
            ["Load level (% and kW)", "Analogue / network", "DCIM"],
            ["Output voltage / current / frequency", "Network (Modbus/SNMP)", "DCIM"],
            ["Battery voltage / temperature", "Network", "DCIM"],
        ], [78 * mm, 46 * mm, 34 * mm], header=("Signal / point", "Type", "Destination")),

        Paragraph("Appendix F — Spare Parts and Maintenance Schedule", SS["H2"]),
        Paragraph(
            "F1  The vendor shall list recommended commissioning spares and two-year operational spares, "
            "including cooling fans, control and communication cards, fuses, and any consumable filters, "
            "with part numbers and quantities.<br/>"
            "F2  A preventive-maintenance schedule shall define the scope and interval of each visit "
            "(typically semi-annual), covering thermographic inspection of terminations, fan condition, "
            "capacitor life assessment, firmware currency, battery impedance / voltage checks and a "
            "functional test of the transfer paths.<br/>"
            "F3  Spare-part availability shall be guaranteed for not less than ten years from "
            "commissioning. The vendor shall state the recommended replacement interval for wear items "
            "such as fans and DC-link / AC capacitors, and for the battery based on its design life.<br/>"
            "F4  A 24x7 emergency response with an on-site attendance target not exceeding eight hours "
            "shall be offered for the warranty period and any subsequent maintenance contract.", SS["Body"]),

        Paragraph("Appendix G — Installation, Coordination and Safety Notes", SS["H2"]),
        Paragraph(
            "G1  The UPS and battery shall be installed in a dedicated, temperature-controlled "
            "electrical room. The installing contractor shall coordinate cable routing, containment and "
            "clearances with the room general-arrangement drawing and the outcome of the maintenance-"
            "clearance RFI.<br/>"
            "G2  Battery rooms or cabinets shall be ventilated in accordance with the cell "
            "manufacturer's requirements, with appropriate hydrogen dispersal for VRLA where applicable, "
            "and shall be provided with suitable signage, eye-wash where required, and restricted access.<br/>"
            "G3  All exposed conductive parts shall be bonded to the electrical-room earth bar. The "
            "protective-earth conductor shall be sized for the prospective fault current, and earth "
            "continuity shall be verified at the SAT.<br/>"
            "G4  Isolation, lock-off and permit-to-work procedures shall be established for maintenance "
            "on the static switch and maintenance bypass so that service can be carried out with the "
            "critical load supported and the UPS safely de-energised.<br/>"
            "G5  Warning labels shall identify the presence of multiple live sources (input, output, "
            "bypass and battery) and the correct de-energisation sequence.", SS["Body"]),

        Paragraph("Appendix H — Quality, Labelling and Delivery", SS["H2"]),
        Paragraph(
            "H1  Manufacture shall be under a certified ISO 9001 quality-management system. Inspection "
            "and test records shall be traceable to the serial number of the delivered unit.<br/>"
            "H2  All internal components, terminals and cables shall be durably labelled and shall "
            "correspond to the as-built wiring diagram. External labelling shall include the unit rating "
            "plate, danger / warning labels and the mimic single-line.<br/>"
            "H3  The unit shall be protected for transport and site storage against mechanical damage, "
            "moisture and dust. Batteries shall be transported and stored per the cell manufacturer's "
            "instructions, and their state-of-charge maintained until commissioning.<br/>"
            "H4  On delivery the contractor shall inspect for transport damage, confirm the delivered "
            "configuration against the approved submittal, and record any discrepancy before "
            "off-loading and positioning.", SS["Body"]),

        Paragraph("Appendix I — Detailed Technical Particulars", SS["H2"]),
        Paragraph(
            "I1  Rectifier / power-factor-corrected front end. The rectifier shall be an IGBT-based, "
            "pulse-width-modulated, unity-power-factor converter drawing near-sinusoidal input current "
            "with total harmonic distortion below 3% at full load, without reliance on external passive "
            "or active harmonic filters. Input power factor shall be not less than 0.99 across the "
            "50-100% load band. The rectifier shall include an adjustable walk-in (soft-start) of 5 to "
            "30 seconds to limit the step imposed on the upstream source, and a selectable input-current "
            "limit to protect a generator source during battery recharge.", SS["Body"]),
        Paragraph(
            "I2  Inverter. The inverter shall be an IGBT, PWM, three-level (or better) topology producing "
            "a low-distortion sinusoidal output. Output voltage total harmonic distortion shall not "
            "exceed 2% for a linear load and 3% for the reference non-linear load of IEC 62040-3. The "
            "inverter shall be rated to supply 100% non-linear load at the full 1000 kVA rating and to "
            "sustain the specified overloads of 125% for 10 minutes and 150% for one minute before "
            "transfer to static bypass.", SS["Body"]),
        Paragraph(
            "I3  DC link and energy storage interface. The DC link shall be continuously regulated so "
            "that battery charging and inverter supply are decoupled, allowing the battery to remain "
            "fully available while the load varies. Transfer between mains-fed and battery-fed operation "
            "shall be seamless with no interruption, phase shift or voltage transient visible to the "
            "critical load. The stored-energy path shall deliver the specified 10 minutes of autonomy at "
            "full rated load.", SS["Body"]),
        Paragraph(
            "I4  Thermal management and cooling. Cooling shall be forced-air, front-to-top, with "
            "redundant, hot-swappable fans monitored for failure and speed. The declared heat rejection "
            "at 25%, 50%, 75% and 100% load shall be consistent with the efficiency figures of Clause 7 "
            "and shall be provided so that the electrical-room cooling design can be validated. The unit "
            "shall operate continuously from 0 to 40 degrees Celsius without derating and shall alarm on "
            "over-temperature before any protective shutdown.", SS["Body"]),
        Paragraph(
            "I5  Protection and discrimination. The UPS shall coordinate with upstream and downstream "
            "protective devices so that a downstream fault is cleared by the nearest device without "
            "tripping the inverter or the whole critical bus. The static switch shall provide sufficient "
            "let-through (rated 125% continuous and a short-duration overload capability) to clear "
            "downstream faults on bypass. Internal faults shall trip only the affected module in a "
            "parallel system, preserving supply to the load.", SS["Body"]),
        Paragraph(
            "I6  Operating modes. The unit shall support, as a minimum: normal double-conversion (VFI) "
            "mode; stored-energy (battery) mode; static-bypass mode; and an external maintenance-bypass "
            "condition. Any high-efficiency or eco mode shall be selectable and shall revert seamlessly "
            "to double-conversion on any disturbance; such modes shall not be the basis of compliance "
            "with the double-conversion efficiency or performance clauses.", SS["Body"]),
        Paragraph(
            "I7  Alarms and event logging. The UPS shall provide a comprehensive alarm set including "
            "mains fail, on battery, low battery, end of autonomy imminent, on bypass, loss of "
            "synchronism, overload, over-temperature, fan failure, charger failure, and common fault. "
            "All events shall be time-stamped and retained in a log of not less than 1000 events, "
            "retrievable locally and over the network. Alarms shall be mapped to the summary volt-free "
            "contact and to the BMS and DCIM.", SS["Body"]),
        Paragraph(
            "I8  Communications and cyber-hardening. Network interfaces shall include Modbus TCP and SNMP "
            "over redundant Ethernet, plus volt-free contacts for the principal states. Unused ports and "
            "services shall be disabled, access shall be role-based with individual credentials, and "
            "firmware shall be updatable only by an authenticated process following the manufacturer's "
            "secure-deployment guide. The UPS shall report load level, remaining autonomy, operating "
            "mode and all alarms to the facility monitoring systems.", SS["Body"]),
        Paragraph(
            "I9  Cabling, terminations and access. Power and control cabling shall enter from the top or "
            "bottom as shown on the layout, terminating on clearly labelled busbars or terminals rated "
            "for the prospective fault current and torqued to the manufacturer's values. All routine "
            "service, component replacement and terminations shall be achievable from the front of the "
            "unit; rear and side access shall not be required. Cable schedules and termination details "
            "shall be provided in the submittal.", SS["Body"]),
        Paragraph(
            "I10  Seismic and structural. The enclosure shall be floor-standing, seismically restrained "
            "for the project seismic zone, and the vendor shall provide plinth loading and fixing "
            "details. The construction shall be powder-coated sheet steel to RAL 7035, with the module "
            "weight (excluding battery) declared and not exceeding the value allowed by the room "
            "structural design.", SS["Body"]),
        Paragraph(
            "I11  Redundancy scenarios. In the N+1 parallel configuration the design shall demonstrate, "
            "by analysis, that the loss or isolation of any single module, static switch or battery "
            "string does not interrupt or overload the critical bus and does not reduce the delivered "
            "autonomy below the specified 10 minutes at full load. Load sharing between modules shall be "
            "within plus or minus 5% at all load levels, and any module shall be isolatable for "
            "maintenance without load interruption, consistent with the Tier III concurrent-"
            "maintainability intent.", SS["Body"]),
        Paragraph(
            "I12  Metering and instrumentation. The unit shall meter, as a minimum, input and output "
            "voltage, current, frequency, real and apparent power, load percentage, battery voltage, "
            "battery current, battery temperature and estimated remaining autonomy, displayed on the "
            "local colour screen and available over the network. Metering accuracy shall be adequate for "
            "energy and capacity-management purposes at the facility.", SS["Body"]),
        Paragraph(
            "I13  Factory quality and traceability. Manufacture shall be under a certified ISO 9001 "
            "quality system with inspection and test records traceable to the delivered serial number. "
            "The unit shall be subjected to the manufacturer's routine production tests in addition to "
            "the witnessed factory acceptance test specified in Appendix C, and the routine-test "
            "certificate shall accompany delivery.", SS["Body"]),
        Paragraph(
            "I14  Environmental and end-of-life. The vendor shall state the recyclability of the "
            "enclosure and major components and the recommended disposal route for spent batteries in "
            "accordance with applicable regulations. Refrigerant-free, forced-air cooling is required. "
            "Materials of construction shall comply with applicable restricted-substance regulations.", SS["Body"]),
        Paragraph(
            "I15  Summary of governing figures. For the avoidance of doubt the governing rated figures "
            "of this specification are: rated capacity 1000 kVA (kVA equal to kW); overall "
            "double-conversion efficiency greater than 96% at 100% load; demonstrated MTBF greater than "
            "200,000 hours; guaranteed backup autonomy of 10 minutes at full rated load; ingress "
            "protection IP42; and a maximum module footprint of 800 by 600 by 1800 millimetres. Any "
            "offered value below these figures is a deviation to be classified and dispositioned by the "
            "consultant before procurement.", SS["Body"]),

        Paragraph("Appendix J — Extended Requirements and Coordination", SS["H2"]),
        Paragraph(
            "J1  Fault level and short-circuit withstand. The vendor shall confirm the prospective "
            "short-circuit current at the UPS input and output terminals and demonstrate that all busbars, "
            "terminals and the static switch withstand the resulting electrodynamic and thermal stresses. "
            "The output short-circuit contribution and the let-through energy of the static bypass shall "
            "be stated so that downstream protective-device coordination can be verified.", SS["Body"]),
        Paragraph(
            "J2  Earthing and bonding. The UPS shall be connected to the electrical-room earthing system "
            "with a protective conductor sized for the prospective earth-fault current. The neutral "
            "arrangement (whether the UPS provides a solidly-earthed neutral, a switched neutral or "
            "relies on the bypass neutral) shall be clearly declared and coordinated with the upstream "
            "and downstream systems to avoid parallel neutral paths and circulating currents.", SS["Body"]),
        Paragraph(
            "J3  Power-quality logging. The UPS shall log input and output power-quality parameters, "
            "including voltage and current harmonics, over a rolling period sufficient for facility "
            "energy and reliability reporting. The data shall be retrievable over the network in a "
            "documented format for import into the facility DCIM.", SS["Body"]),
        Paragraph(
            "J4  Harmonic study support. Where required, the vendor shall provide the input-current "
            "harmonic spectrum at 25%, 50%, 75% and 100% load to support the project harmonic study, and "
            "shall confirm compatibility with the standby generator source without exceeding the "
            "generator's allowable voltage-distortion and load-step limits.", SS["Body"]),
        Paragraph(
            "J5  Interface with fire detection and EPO. The UPS shall accept an emergency-power-off (EPO) "
            "signal that safely removes output and, where required, isolates the battery, in coordination "
            "with the room fire-detection and suppression system. The EPO circuit shall be monitored, and "
            "its operation and reset procedure documented.", SS["Body"]),
        Paragraph(
            "J6  Commissioning agent and witnessing. Commissioning shall be performed by a "
            "manufacturer-authorised engineer. The consultant and client shall be given not less than ten "
            "working days' notice of the factory acceptance test and the site integrated systems test so "
            "that they may witness. The commissioning records shall be signed off by all parties before "
            "handover is accepted.", SS["Body"]),
        Paragraph(
            "J7  Training. The vendor shall deliver operator and first-line-maintenance training to the "
            "facility team, covering normal operation, alarm interpretation, safe isolation using the "
            "maintenance bypass, and the escalation procedure. Training material and attendance records "
            "shall form part of the handover documentation.", SS["Body"]),
        Paragraph(
            "J8  Availability and service-level targets. The vendor shall state the expected availability "
            "of the offered configuration and the service-level targets of any maintenance contract, "
            "including the emergency-response time, the on-site attendance target and the mean time to "
            "repair for field-replaceable items. These shall be consistent with the reliability figures "
            "of Clause 10 and the Tier III availability intent.", SS["Body"]),
        Paragraph(
            "J9  Environmental monitoring. The UPS and battery installation shall interface with the room "
            "environmental monitoring (temperature and, where applicable, hydrogen for VRLA) so that any "
            "excursion is alarmed to the BMS. Battery temperature shall be used for charge compensation "
            "and reported for life estimation.", SS["Body"]),
        Paragraph(
            "J10  Seismic anchoring and loads. The vendor shall provide the seismic qualification basis, "
            "the anchoring detail and the static and dynamic loads imposed on the plinth, so that the "
            "structural design and the fixings can be verified for the project seismic zone.", SS["Body"]),
        Paragraph(
            "J11  Spares interchangeability. Field-replaceable modules, fans and control cards shall be "
            "interchangeable between identical units on the project without calibration, to minimise the "
            "mean time to repair and the spares holding. The vendor shall confirm the degree of "
            "interchangeability and any firmware-matching requirement.", SS["Body"]),
        Paragraph(
            "J12  Documentation format. All documentation shall be provided in English, in both editable "
            "and PDF formats, indexed and cross-referenced to the specification clauses. Drawings shall "
            "carry the project number and revision status, and the operation and maintenance manual shall "
            "include the safe-isolation and maintenance-bypass procedures in full.", SS["Body"]),
        Paragraph(
            "J13  Acceptance criteria. Acceptance of the UPS shall be conditional on: successful factory "
            "and site acceptance tests; verification of the 10-minute full-load autonomy; demonstration "
            "of seamless transfers; confirmation of the greater-than-96% efficiency; evidence of the "
            "greater-than-200,000-hour MTBF basis; a stated ingress-protection rating; and delivery of "
            "the complete documentation set. Any outstanding item shall be listed as a defect to be "
            "closed before final acceptance.", SS["Body"]),
        Paragraph(
            "J14  Order of precedence. In the event of conflict, the order of precedence shall be: this "
            "specification and its appendices; the referenced standards (most onerous governing); the "
            "approved submittal; and the manufacturer's standard literature. No statement in the "
            "manufacturer's literature shall reduce a requirement of this specification unless expressly "
            "accepted in writing by the consultant.", SS["Body"]),

        Paragraph("Appendix K — Schedule of Technical Particulars", SS["H2"]),
        Paragraph(
            "The vendor shall complete the schedule below, entering the offered value against each "
            "specified particular. Any offered value that does not meet the specified value shall be "
            "declared as a deviation and classified by the consultant.", SS["Body"]),
        spec_table([
            ["Rated apparent power", "1000 kVA", "Vendor to state"],
            ["Rated active power", "1000 kW (unity PF)", "Vendor to state"],
            ["Topology", "Online double-conversion (VFI)", "Vendor to state"],
            ["IEC 62040-3 classification", "VFI-SS-111", "Vendor to state"],
            ["Efficiency at 100% load", "&gt; 96%", "Vendor to state"],
            ["Efficiency at 50% load", "&gt; 95%", "Vendor to state"],
            ["Input voltage", "380-415 V, 3-phase", "Vendor to state"],
            ["Input frequency", "50 Hz (&plusmn; 2%)", "Vendor to state"],
            ["Input current THD", "&lt; 3% at full load", "Vendor to state"],
            ["Input power factor", "&ge; 0.99 at full load", "Vendor to state"],
            ["Output voltage", "400 V, 3-phase, 4-wire", "Vendor to state"],
            ["Output THD (linear load)", "&lt; 2%", "Vendor to state"],
            ["Output THD (non-linear)", "&lt; 3%", "Vendor to state"],
            ["Overload (10 min)", "125% of rating", "Vendor to state"],
            ["Overload (1 min)", "150% of rating", "Vendor to state"],
            ["Reliability (MTBF)", "&gt; 200,000 hours", "Vendor to state"],
            ["MTTR (module)", "&le; 30 minutes", "Vendor to state"],
            ["Backup / autonomy", "10 minutes at full load", "Vendor to state"],
            ["Battery end-of-discharge", "1.67 V/cell at 25 &deg;C", "Vendor to state"],
            ["Static bypass rating", "100% continuous", "Vendor to state"],
            ["Parallel capability", "Up to 4 modules, N+1", "Vendor to state"],
            ["Load sharing accuracy", "&plusmn; 5%", "Vendor to state"],
            ["Ingress protection", "IP42 (stated)", "Vendor to state"],
            ["Operating temperature", "0-40 &deg;C, no derating", "Vendor to state"],
            ["Relative humidity", "&le; 95% non-condensing", "Vendor to state"],
            ["Acoustic noise", "&le; 72 dB(A) at 1 m", "Vendor to state"],
            ["Dimensions (W x D x H)", "&le; 800 x 600 x 1800 mm", "Vendor to state"],
            ["Enclosure finish", "Powder-coated steel RAL 7035", "Vendor to state"],
            ["Communications", "Modbus TCP, SNMP, volt-free", "Vendor to state"],
            ["Warranty", "&ge; 24 months from commissioning", "Vendor to state"],
        ], [52 * mm, 66 * mm, 56 * mm], header=("Particular", "Specified value", "Offered value")),
        Paragraph(
            "K1  The completed schedule, together with the clause-by-clause compliance matrix of Appendix "
            "A, forms the primary basis of the consultant's technical evaluation. Entries left blank or "
            "marked 'to be confirmed' shall be treated as non-compliant until evidenced.<br/>"
            "K2  Where the offered value exceeds the specified value the excess shall be stated; where it "
            "falls short it shall be declared as a deviation with the vendor's justification and the "
            "proposed means of mitigation.<br/>"
            "K3  The specified values in this schedule are drawn from Sections 4 to 22 of this "
            "specification and, in the event of a transcription discrepancy, the body of the "
            "specification shall govern.<br/>"
            "K4  The vendor shall additionally state, against each particular, the datasheet page and the "
            "test certificate that evidence the offered value, so that the consultant can trace every "
            "entry to its source during evaluation. Unevidenced entries carry no weight in the "
            "assessment.<br/>"
            "K5  The governing figures of this specification remain, for the avoidance of doubt: rated "
            "capacity 1000 kVA; overall double-conversion efficiency greater than 96% at full load; "
            "demonstrated MTBF greater than 200,000 hours; guaranteed backup autonomy of 10 minutes at "
            "full rated load; ingress protection IP42; and a maximum module footprint of 800 by 600 by "
            "1800 millimetres. Any offered value below these figures constitutes a deviation for "
            "disposition by the consultant before procurement.", SS["Body"]),
    ]
    build_pdf(fp, flow)
    return fp


# --------------------------------------------------------------------------- #
# 2. Generator Specification — DC-SPEC-GENERATOR-001.pdf
# --------------------------------------------------------------------------- #
def gen_generator_spec():
    fp = path("specs", "DC-SPEC-GENERATOR-001.pdf")
    flow = title_block(
        "DC-SPEC-GENERATOR-001",
        "Technical Specification — Standby Diesel Generator",
        [
            ("Project", PROJECT),
            ("Client", CLIENT),
            ("Consultant", CONSULTANT),
            ("Discipline", "Electrical"),
            ("Revision", "Rev 1.0 — Issued for Construction"),
            ("Date", "09 January 2024"),
        ],
    )
    flow += [
        Paragraph("1.  Scope", SS["H2"]),
        Paragraph(
            "This specification defines the requirements for the standby diesel generating sets "
            f"providing emergency backup power to {PROJECT}. The generating plant shall be configured "
            "to sustain the full facility load on loss of utility supply, arranged in an N+1 redundant "
            "topology.", SS["Body"]),
        Paragraph(
            "The generating plant is the primary source of standby power for the facility and shall "
            "assume the full site load, including cooling and critical UPS loads, following a utility "
            "failure. All requirements below are mandatory unless a deviation is approved in writing.", SS["Body"]),
        Paragraph(
            "1.1  The scope covers the diesel engine, alternator, base-frame fuel tank, control and "
            "protection system, exhaust and silencing, cooling, starting system, acoustic enclosure or "
            "plant-room installation, paralleling switchgear interface, fuel-oil system and all factory "
            "and site testing, commissioning and warranty of the generating plant.<br/>"
            "1.2  The generating plant shall be coordinated with the UPS (spec DC-SPEC-UPS-001), the "
            "main LV switchboard and the automatic mains-failure (AMF) / automatic transfer scheme so "
            "that the facility rides through a utility failure on UPS stored energy until the generators "
            "assume the load.<br/>"
            "1.3  The design shall support the Tier III concurrently-maintainable intent: any single set "
            "may be taken out of service for maintenance without loss of standby capability to the load.", SS["Body"]),

        Paragraph("2.  Codes, Standards and References", SS["H2"]),
        Paragraph(
            "The generating plant and sub-systems shall comply with the latest editions of the standards "
            "below. Where conflict arises, the most onerous requirement governs.", SS["Body"]),
        spec_table([
            ["ISO 8528", "Reciprocating IC engine driven a.c. generating sets", "Genset"],
            ["BS 3456", "Testing / performance of electrical equipment", "Testing"],
            ["US EPA Tier IV", "Non-road diesel exhaust emission limits", "Emissions"],
            ["IEC 60034", "Rotating electrical machines (alternator)", "Alternator"],
            ["IEC 60146", "Semiconductor converters (AVR / controls)", "Controls"],
            ["ISO 3046", "Reciprocating IC engines — performance", "Engine"],
            ["NFPA 110", "Emergency and standby power systems", "System"],
        ], [34 * mm, 104 * mm, 36 * mm], header=("Standard", "Title / Subject", "Category")),

        Paragraph("3.  Rated Performance Requirements", SS["H2"]),
        spec_table([
            ["Rated capacity", "2000 kVA (prime / standby rating)", "Clause 4"],
            ["Emissions compliance", "US EPA Tier IV compliant", "Clause 5"],
            ["Redundancy configuration", "N+1", "Clause 7"],
            ["Emissions test standard", "BS 3456", "Clause 5"],
            ["Reliability (MTBF)", "&gt; 180,000 hours", "Clause 6"],
            ["Output voltage", "415 V, 3-phase, 50 Hz", "Clause 4"],
            ["Fuel autonomy", "8 hours at full load (belly tank)", "Clause 8"],
            ["Start / on-load", "&lt; 15 seconds to on-load", "Clause 9"],
        ], [46 * mm, 92 * mm, 36 * mm]),

        Paragraph("4.  Rated Capacity and Output", SS["H2"]),
        Paragraph(
            "4.1  Each generating set shall have a rated capacity of 2000 kVA at the prime / standby "
            "rating, delivering the full rated output at site conditions without derating.<br/>"
            "4.2  Rated output voltage shall be 415 V, 3-phase, at 50 Hz, with voltage regulation "
            "within +/- 1% at steady state.<br/>"
            "4.3  The set shall accept a single-step load acceptance of 100% of rated load in one step "
            "where the connected load profile requires it.<br/>"
            "4.4  Ratings shall be declared at site reference conditions (ambient up to 45 &deg;C, "
            "altitude and humidity per site) with the derated output shown against ISO standard "
            "reference conditions. The 2000 kVA rating shall be the net site-rated output after all "
            "parasitic and derating factors.<br/>"
            "4.5  The alternator shall be brushless, self-exciting, with a three-phase sensing AVR "
            "holding voltage within &plusmn; 1% steady state and &plusmn; 15% transient for the specified "
            "step load, recovering to within &plusmn; 3% within 3 seconds.", SS["Body"]),
        spec_table([
            ["Prime / standby rating", "2000 kVA", "Clause 4.1"],
            ["Output voltage", "415 V, 3-phase, 4-wire", "Clause 4.2"],
            ["Frequency", "50 Hz", "Clause 4.2"],
            ["Steady-state voltage reg.", "&plusmn; 1%", "Clause 4.2"],
            ["Transient voltage dip", "&le; 15%, recover &lt; 3 s", "Clause 4.5"],
            ["Load acceptance", "100% in one step (as required)", "Clause 4.3"],
        ], [50 * mm, 88 * mm, 36 * mm], header=("Output parameter", "Requirement", "Reference")),

        Paragraph("5.  Engine, Fuel and Emissions", SS["H2"]),
        Paragraph(
            "5.1  Each generating set shall be certified US EPA Tier IV compliant for exhaust "
            "emissions.<br/>"
            "5.2  Emissions and performance testing shall follow BS 3456, and certified test reports "
            "shall accompany the submittal.<br/>"
            "5.3  The engine shall be a four-stroke, turbocharged, water-cooled compression-ignition "
            "diesel engine from an established manufacturer with local service support.<br/>"
            "5.4  The engine shall be governed by an electronic governor holding frequency within "
            "&plusmn; 0.25% at steady state (isochronous) and within &plusmn; 5% transient for the "
            "specified step load. The fuel system shall be suitable for the locally available diesel "
            "grade, with duplex fuel filtration and a water separator.<br/>"
            "5.5  Any after-treatment (SCR / DPF) required to achieve Tier IV shall be integral, with "
            "reagent storage and dosing as required, and shall not compromise the start and load "
            "acceptance requirements of Clause 9.", SS["Body"]),

        Paragraph("6.  Reliability and MTBF", SS["H2"]),
        Paragraph(
            "6.1  The demonstrated MTBF of the complete generating set shall exceed 180,000 hours, "
            "evidenced by manufacturer field reliability data.<br/>"
            "6.2  The reliability figure shall cover the complete set including engine, alternator and "
            "control system.<br/>"
            "6.3  The vendor shall state the field population and service-hour basis for the declared "
            "MTBF exceeding 180,000 hours. Mean Time To Repair for common field-replaceable items shall "
            "be declared with the recommended spares holding.", SS["Body"]),

        Paragraph("7.  Redundancy Configuration", SS["H2"]),
        Paragraph(
            "7.1  The generating plant shall be arranged N+1: one redundant set beyond that required "
            "to carry the full facility load.<br/>"
            "7.2  The N+1 arrangement shall be reflected in the single-line diagram, with automatic "
            "load sharing across sets on a common standby bus.<br/>"
            "7.3  Paralleling controls shall provide automatic synchronising, symmetrical kW and kVAr "
            "load sharing within &plusmn; 5%, and automatic load-dependent start/stop so that sets are "
            "added or shed to match demand while preserving the N+1 margin.<br/>"
            "7.4  Failure of any one set or its controls shall not prevent the remaining sets from "
            "carrying the full facility load, consistent with the concurrent-maintainability intent.", SS["Body"]),

        Paragraph("8.  Fuel Storage and Autonomy", SS["H2"]),
        Paragraph(
            "8.1  On-site fuel storage shall provide a minimum of 8 hours autonomy at full load from "
            "the integral belly tank, extendable via bulk-tank make-up.<br/>"
            "8.2  The fuel autonomy of 8 hours at full load is the minimum stored-energy run time "
            "before bulk-tank replenishment is required, and shall be verified by calculation and "
            "witnessed run test.<br/>"
            "8.3  The fuel system shall include a bulk storage tank with automatic transfer to the "
            "belly/day tank, high/low level alarms, bunding to 110% of tank capacity, and provision for "
            "fuel polishing. The belly tank shall be double-skinned with leak detection.<br/>"
            "8.4  The 8-hour full-load autonomy shall be maintained with the plant operating at the "
            "N configuration; the fuel calculation shall be submitted for review.", SS["Body"]),

        Paragraph("9.  Starting and Load Acceptance", SS["H2"]),
        Paragraph(
            "9.1  Each set shall reach on-load condition within 15 seconds of a utility failure "
            "signal, including crank, start and voltage-stabilisation time.<br/>"
            "9.2  The start sequence shall be initiated automatically on detection of a sustained "
            "utility failure via the mains-failure signal.<br/>"
            "9.3  The starting system shall be dual (redundant battery banks with independent chargers) "
            "or an approved equivalent, with jacket-water heaters maintaining the engine in a "
            "ready-to-start warm condition to guarantee the sub-15-second on-load time.<br/>"
            "9.4  On restoration of utility supply the plant shall retransfer the load per the AMF "
            "scheme and run on for a cool-down period before shutdown.", SS["Body"]),

        Paragraph("10.  Cooling, Exhaust and Acoustics", SS["H2"]),
        Paragraph(
            "10.1  Cooling shall be by engine-mounted or remote radiator sized for continuous full-load "
            "operation at site ambient. Air intake and discharge shall be coordinated with the plant "
            "room / enclosure ventilation.<br/>"
            "10.2  The exhaust system shall include a residential-grade silencer, flexible bellows, "
            "lagging and rain protection, and shall discharge clear of air intakes.<br/>"
            "10.3  Where an outdoor enclosure is provided it shall be weatherproof (minimum IP44), "
            "acoustically treated to meet the site boundary noise limit, and provide safe internal "
            "access for maintenance.", SS["Body"]),

        Paragraph("11.  Controls, Protection and Monitoring", SS["H2"]),
        Paragraph(
            "11.1  Each set shall have a microprocessor control providing engine and alternator "
            "protection (over/under voltage and frequency, reverse power, over-current, earth fault, "
            "over-temperature, low oil pressure, over-speed), metering and an event log.<br/>"
            "11.2  Status and alarms shall be reported to the BMS via volt-free contacts and Modbus TCP, "
            "including running, on-load, common fault, fuel level and battery condition.<br/>"
            "11.3  Controls shall support remote start-inhibit for maintenance and a test-on-load "
            "facility with load-bank connection provisions.", SS["Body"]),

        Paragraph("12.  Inspection, Testing and Commissioning", SS["H2"]),
        Paragraph(
            "12.1  A witnessed factory acceptance test per BS 3456 / ISO 8528 shall demonstrate rated "
            "output, governing, voltage regulation, step-load acceptance and protection functions "
            "before dispatch.<br/>"
            "12.2  Site testing shall include a full-load test on a load bank, an 8-hour fuel-autonomy "
            "verification, black-building start within 15 seconds, N+1 load-sharing and an integrated "
            "systems test with the UPS and AMF scheme.", SS["Body"]),
        spec_table([
            ["Rated output / heat run", "100% of 2000 kVA", "FAT"],
            ["Governing & AVR", "Steady-state and transient limits", "FAT"],
            ["Start / on-load time", "&lt; 15 s from mains-fail signal", "FAT / SAT"],
            ["Fuel autonomy", "8 h at full load (witnessed)", "SAT"],
            ["N+1 load sharing", "&plusmn; 5% kW / kVAr", "SAT"],
            ["Integrated systems test", "Generator + UPS + AMF sequence", "SAT"],
        ], [46 * mm, 92 * mm, 36 * mm], header=("Test", "Acceptance basis", "Stage")),

        Paragraph("13.  Warranty, Spares and Support", SS["H2"]),
        Paragraph(
            "13.1  The generating plant shall carry a manufacturer's warranty of not less than 24 months "
            "from commissioning. Recommended two-year spares and consumables shall be listed.<br/>"
            "13.2  The vendor shall confirm local service support, spare-part availability for not less "
            "than 10 years, and preventive-maintenance intervals.", SS["Body"]),

        Paragraph("14.  Compliance and Documentation", SS["H2"]),
        Paragraph(
            "The vendor shall submit Tier IV emissions certification, BS 3456 test reports, single-line "
            "diagrams of the N+1 arrangement, fuel-autonomy calculations, general-arrangement drawings, "
            "and a clause-by-clause compliance statement. Deviations shall be classified CRITICAL, MAJOR "
            "or MINOR by the consultant, with any shortfall in capacity, emissions compliance, autonomy "
            "or start time treated as CRITICAL.", SS["Body"]),

        Paragraph("15.  Appendix A — Clause-by-Clause Compliance Matrix", SS["H2"]),
        Paragraph(
            "The vendor shall complete the matrix below against every rated parameter, entering COMPLY, "
            "DEVIATE or NOTE and cross-referencing the evidencing datasheet or certificate.", SS["Body"]),
        spec_table([
            ["G1", "Rated capacity 2000 kVA (site rating)", "Clause 4"],
            ["G2", "US EPA Tier IV emissions certified", "Clause 5"],
            ["G3", "Tested to BS 3456", "Clause 5"],
            ["G4", "Demonstrated MTBF &gt; 180,000 hours", "Clause 6"],
            ["G5", "N+1 redundancy, load share &plusmn; 5%", "Clause 7"],
            ["G6", "Output 415 V, 3-ph, 50 Hz; reg. &plusmn; 1%", "Clause 4"],
            ["G7", "Fuel autonomy 8 h at full load", "Clause 8"],
            ["G8", "Start / on-load &lt; 15 s", "Clause 9"],
        ], [16 * mm, 122 * mm, 36 * mm], header=("Ref", "Requirement", "Spec clause")),

        Paragraph("16.  Appendix B — Fuel, Cooling and Exhaust Detail", SS["H2"]),
        Paragraph(
            "16.1  The fuel system shall comprise a base-frame belly tank sized for a minimum of 8 hours "
            "full-load autonomy, a bulk storage tank with automatic transfer, duplex filtration, a "
            "water separator, and bunding to 110% of the largest tank. High and low level alarms shall "
            "be reported to the BMS.<br/>"
            "16.2  Cooling shall be sized for continuous full-load operation at the site design ambient, "
            "with intake and discharge attenuation coordinated with the plant-room or enclosure "
            "ventilation to avoid recirculation and to meet the boundary noise limit.<br/>"
            "16.3  The exhaust system shall include a residential-grade silencer, flexible bellows, "
            "lagging and rain protection, discharging clear of air intakes and occupied areas, and shall "
            "incorporate any after-treatment required for Tier IV compliance.", SS["Body"]),

        Paragraph("17.  Appendix C — Controls, Protection and Interface Schedule", SS["H2"]),
        Paragraph(
            "The generating set control shall provide, as a minimum, the protection functions and BMS "
            "signals below. Protection shall trip and alarm; status signals shall be available as "
            "volt-free contacts and over Modbus TCP.", SS["Body"]),
        spec_table([
            ["Over / under voltage & frequency", "Protection", "Trip + alarm"],
            ["Reverse power / over-current", "Protection", "Trip + alarm"],
            ["Over-speed / over-temperature", "Protection", "Trip + alarm"],
            ["Low oil pressure / low fuel", "Protection / alarm", "Trip / alarm"],
            ["Set running / on-load", "Status", "BMS"],
            ["Common fault / not-in-auto", "Status", "BMS + alarm"],
            ["Fuel level / battery condition", "Analogue / status", "BMS"],
        ], [70 * mm, 40 * mm, 48 * mm], header=("Function / signal", "Category", "Action / destination")),

        Paragraph("18.  Appendix D — Installation, Commissioning and Handover", SS["H2"]),
        Paragraph(
            "18.1  Installation shall follow the manufacturer's instructions, NFPA 110 and the project "
            "earthing specification. Sets shall be mounted on anti-vibration mounts on a level plinth "
            "designed for the static and dynamic loads, with the required maintenance clearances.<br/>"
            "18.2  Commissioning shall include pre-start checks, first start and governing / AVR "
            "verification, protection-function testing, a full-load load-bank test, the 8-hour "
            "fuel-autonomy verification, N+1 synchronising and load-sharing, and the integrated systems "
            "test with the UPS and automatic transfer scheme.<br/>"
            "18.3  Handover documentation shall include as-built drawings, all test and emissions "
            "certificates, the operation and maintenance manual, the recommended spares list, the "
            "warranty certificate and the maintenance schedule, with operator training delivered and "
            "recorded before acceptance.", SS["Body"]),

        Paragraph("19.  Appendix E — Schedule of Technical Particulars", SS["H2"]),
        Paragraph(
            "The vendor shall complete the schedule below, entering the offered value against each "
            "specified particular. Any offered value not meeting the specified value shall be declared "
            "as a deviation and classified by the consultant.", SS["Body"]),
        spec_table([
            ["Rated capacity", "2000 kVA (site standby)", "Vendor to state"],
            ["Output voltage / frequency", "415 V, 3-phase, 50 Hz", "Vendor to state"],
            ["Steady-state voltage reg.", "&plusmn; 1%", "Vendor to state"],
            ["Transient voltage dip", "&le; 15%, recover &lt; 3 s", "Vendor to state"],
            ["Frequency governing", "Isochronous, &plusmn; 0.25%", "Vendor to state"],
            ["Emissions compliance", "US EPA Tier IV", "Vendor to state"],
            ["Emissions / test standard", "BS 3456", "Vendor to state"],
            ["Reliability (MTBF)", "&gt; 180,000 hours", "Vendor to state"],
            ["Redundancy", "N+1", "Vendor to state"],
            ["Load sharing accuracy", "&plusmn; 5%", "Vendor to state"],
            ["Fuel autonomy", "8 hours at full load", "Vendor to state"],
            ["Start / on-load time", "&lt; 15 seconds", "Vendor to state"],
            ["Load acceptance", "100% single step", "Vendor to state"],
            ["Starting system", "Dual / redundant", "Vendor to state"],
            ["Warranty", "&ge; 24 months", "Vendor to state"],
        ], [52 * mm, 60 * mm, 62 * mm], header=("Particular", "Specified value", "Offered value")),
        Paragraph(
            "19.1  The completed schedule, together with the compliance matrix of Appendix A, forms the "
            "primary basis of the consultant's technical evaluation. Entries left blank or marked 'to be "
            "confirmed' shall be treated as non-compliant until evidenced.<br/>"
            "19.2  Any shortfall against the specified capacity, emissions compliance, reliability, fuel "
            "autonomy or start time shall be classified as a CRITICAL deviation. The specified values are "
            "drawn from the body of this specification, which shall govern in the event of any "
            "transcription discrepancy.", SS["Body"]),

        Paragraph("20.  Appendix F — Acceptance Criteria and Order of Precedence", SS["H2"]),
        Paragraph(
            "20.1  Acceptance of the generating plant shall be conditional on successful factory and site "
            "acceptance tests, verification of the 8-hour full-load fuel autonomy, demonstration of the "
            "sub-15-second start-to-on-load performance, confirmation of the N+1 load-sharing behaviour, "
            "and delivery of the complete documentation and certification set.<br/>"
            "20.2  In the event of conflict, the order of precedence shall be: this specification and its "
            "appendices; the referenced standards, with the most onerous governing; the approved "
            "submittal; and the manufacturer's standard literature. No statement in the manufacturer's "
            "literature shall reduce a requirement of this specification unless expressly accepted in "
            "writing by the consultant.<br/>"
            "20.3  Any outstanding item at the time of provisional acceptance shall be recorded as a "
            "defect with an agreed close-out date, and final acceptance shall be withheld until all "
            "critical and major defects are closed.", SS["Body"]),
    ]
    build_pdf(fp, flow)
    return fp


# --------------------------------------------------------------------------- #
# 3. UPS Submittal (Eaton 9395) — DELIBERATE deviations
# --------------------------------------------------------------------------- #
def gen_ups_submittal():
    fp = path("submittals", "SUBMITTAL-UPS-Eaton-9395.pdf")
    flow = title_block(
        "SUBMITTAL-UPS-Eaton-9395",
        "Vendor Technical Submittal — Eaton 93PM / 9395 UPS",
        [
            ("Project", PROJECT),
            ("Client", CLIENT),
            ("Reviewing Consultant", CONSULTANT),
            ("Vendor", "Eaton Power Quality Pvt. Ltd."),
            ("Model", "Eaton 9395 (93PM series)"),
            ("Against Specification", "DC-SPEC-UPS-001"),
            ("Submittal Date", "22 January 2024"),
        ],
    )
    flow += [
        Paragraph("1.  Introduction", SS["H2"]),
        Paragraph(
            "Eaton is pleased to submit the 9395 static UPS for review against specification "
            "DC-SPEC-UPS-001. The offered unit employs online double-conversion topology and is "
            "type-tested to IEC 62040-3 Class 1. Declared performance values are tabulated below for "
            "the consultant's compliance assessment.", SS["Body"]),
        Paragraph(
            "1.1  This submittal covers the Eaton 93PM / 9395 static UPS proposed for the critical IT "
            "load of the facility. It provides the declared technical data, the vendor's clause-by-clause "
            "compliance position, product description, battery proposal, testing approach and warranty "
            "terms for the consultant's review and disposition.<br/>"
            "1.2  Eaton acknowledges that the specification requires a rated capacity of 1000 kVA, an "
            "overall double-conversion efficiency of greater than 96% at full load, a demonstrated MTBF "
            "greater than 200,000 hours and a stated ingress-protection rating. The offered position on "
            "each of these items is declared transparently in Sections 2 and 3 so that any deviation can "
            "be dispositioned by the consultant prior to purchase-order release.<br/>"
            "1.3  Where this submittal is silent on a specification clause, the specification requirement "
            "shall be taken as accepted. Deviations are limited to those explicitly noted below.", SS["Body"]),

        Paragraph("2.  Product Overview — Eaton 9395 (93PM series)", SS["H2"]),
        Paragraph(
            "2.1  The 9395 is a transformerless, three-phase, online double-conversion UPS using IGBT "
            "rectifier and inverter stages with a continuously regulated DC link. It provides "
            "voltage-and-frequency-independent (VFI) conditioned power to the critical load and isolates "
            "the load from upstream mains disturbances.<br/>"
            "2.2  The unit incorporates an integral continuously-rated static bypass and provisions for "
            "an external maintenance bypass, colour touch-screen display, event logging and network "
            "communications. Hot-swappable fans and front-access serviceability are standard.<br/>"
            "2.3  An Energy Saver System (ESS) high-efficiency mode is available and, where the site "
            "permits its use, can raise operating efficiency significantly above the double-conversion "
            "figure; ESS is offered as an option and is not relied upon for the double-conversion "
            "performance declared below.", SS["Body"]),

        Paragraph("3.  Declared Technical Data", SS["H2"]),
        spec_table([
            ["Rated capacity", "800 kVA", "Offered — see note 1"],
            ["Topology", "Online double-conversion (VFI-SS-111)", "Compliant"],
            ["Standards compliance", "IEC 62040-3 Class 1 (VFI)", "Compliant"],
            ["Overall efficiency", "&gt; 94% at 100% load", "Offered — see note 2"],
            ["Input voltage range", "380-415 V, 3-phase, 50 Hz", "Compliant"],
            ["Reliability (MTBF)", "150,000 hours", "Offered — see note 3"],
            ["Backup / autonomy", "10 minutes at full rated load", "Compliant"],
            ["Ingress protection", "Not stated", "See note 4"],
            ["Dimensions (W x D x H)", "800 x 600 x 1800 mm", "Compliant"],
        ], [42 * mm, 84 * mm, 48 * mm], header=("Parameter", "Declared Value", "Vendor Remark")),

        Paragraph("4.  Vendor Notes and Declared Deviations", SS["H2"]),
        Paragraph(
            "<b>Note 1 (Capacity — deviation).</b> The 9395 frame offered for this package is rated at "
            "800 kVA against the specified 1000 kVA. Eaton proposes this as the nearest standard frame "
            "available on the required delivery programme; a 1000 kVA frame is available on request at an "
            "extended lead time of approximately 10-12 weeks. The offered rated capacity is therefore "
            "800 kVA.<br/>"
            "<b>Note 2 (Efficiency — deviation).</b> Guaranteed overall efficiency in double-conversion "
            "mode is &gt; 94% at 100% load, against the specified &gt; 96%. In Energy Saver System (ESS) "
            "mode an efficiency of &gt; 99% is achievable, but ESS is a high-efficiency bypass mode and "
            "is not offered as the basis of double-conversion compliance.<br/>"
            "<b>Note 3 (MTBF — deviation).</b> Manufacturer field data indicates an MTBF of 150,000 "
            "hours for the module, against the specified &gt; 200,000 hours. Eaton considers this figure "
            "representative of the installed base for this frame size.<br/>"
            "<b>Note 4 (Ingress protection — not stated).</b> An ingress-protection (IP) rating is not "
            "stated in this revision of the submittal and will be confirmed on request. The unit is "
            "designed for installation in a clean, controlled indoor electrical room.", SS["Body"]),

        Paragraph("5.  Electrical Performance Detail", SS["H2"]),
        Paragraph(
            "5.1  Input: the rectifier accepts 380-415 V, 3-phase, 50 Hz and provides low input current "
            "distortion (THDi typically below 3% at full load) with a near-unity input power factor, "
            "compatible with generator operation through an adjustable walk-in.<br/>"
            "5.2  Output: rated output is 400 V, 3-phase four-wire, 50 Hz, with tight static and dynamic "
            "regulation and low output voltage distortion for both linear and non-linear loads. The unit "
            "supports 100% non-linear load at the offered rating.<br/>"
            "5.3  Overload: the offered unit sustains 125% for 10 minutes and 150% for 1 minute before "
            "transfer to static bypass, consistent with the specification.<br/>"
            "5.4  All electrical performance figures other than the capacity, efficiency and MTBF items "
            "declared in Section 4 are offered as compliant with DC-SPEC-UPS-001.", SS["Body"]),
        spec_table([
            ["Rated output voltage", "400 V, 3-ph, 4-wire, 50 Hz", "Compliant"],
            ["Input THDi", "&lt; 3% at full load", "Compliant"],
            ["Input power factor", "&ge; 0.99 at full load", "Compliant"],
            ["Output THDv (linear)", "&lt; 2%", "Compliant"],
            ["Overload (double-conv.)", "125% / 10 min; 150% / 1 min", "Compliant"],
            ["Transfer to bypass", "Seamless (zero break)", "Compliant"],
        ], [50 * mm, 82 * mm, 42 * mm], header=("Parameter", "Declared Value", "Position")),

        Paragraph("6.  Battery and Autonomy Proposal", SS["H2"]),
        Paragraph(
            "6.1  Eaton offers a VRLA battery configured to deliver 10 minutes of autonomy at the "
            "offered full rated load, to a 1.67 V/cell end-of-discharge at 25 &deg;C, matching the "
            "specified backup duration of 10 minutes at full load.<br/>"
            "6.2  Batteries are arranged in parallel strings, each with its own protective disconnect, "
            "and are monitored for string voltage and temperature. A temperature-compensated charger "
            "restores capacity within the specified recharge period.<br/>"
            "6.3  The autonomy figure will be verified by a full-load battery-discharge test at the "
            "factory acceptance test and recorded in the test report. Note that the autonomy is quoted "
            "at the offered 800 kVA frame rating (see Note 1).", SS["Body"]),

        Paragraph("7.  Mechanical, Cooling and Communications", SS["H2"]),
        Paragraph(
            "7.1  The unit is floor-standing sheet-steel construction, RAL 7035, with front access for "
            "all service and cable termination, within the specified maximum footprint of "
            "800 x 600 x 1800 mm.<br/>"
            "7.2  Cooling is forced-air (front-to-top) with redundant hot-swappable fans. Acoustic noise "
            "is within typical electrical-room limits.<br/>"
            "7.3  Communications include volt-free summary contacts, Modbus TCP and SNMP over Ethernet, "
            "with a colour touch-screen local display and an event log for BMS / DCIM integration.<br/>"
            "7.4  The ingress-protection rating of the enclosure is to be confirmed (see Note 4).", SS["Body"]),

        Paragraph("8.  Standards, Testing and Quality", SS["H2"]),
        Paragraph(
            "8.1  The 9395 is type-tested and certified to IEC 62040-3 Class 1 (VFI) and complies with "
            "the applicable IEC 62040-1 safety and IEC 62040-2 EMC requirements.<br/>"
            "8.2  A witnessed factory acceptance test can be provided covering full-load heat run, "
            "efficiency measurement at part and full load, battery-discharge autonomy and transfer "
            "tests. Type-test certificates are available on request.<br/>"
            "8.3  Site commissioning is by an Eaton factory-trained engineer, including integrated "
            "testing with the standby generator and the automatic transfer scheme.", SS["Body"]),

        Paragraph("9.  Warranty and Support", SS["H2"]),
        Paragraph(
            "9.1  The offered unit carries a standard 24-month warranty from commissioning, extendable "
            "by service contract. Batteries carry the manufacturer's pro-rata warranty.<br/>"
            "9.2  Eaton Power Quality Pvt. Ltd. provides local service coverage with spare-part "
            "availability and a 24x7 response option for the facility.", SS["Body"]),

        Paragraph("10.  Compliance Statement", SS["H2"]),
        Paragraph(
            "Eaton confirms the offered 9395 unit complies with the topology, standards, input voltage, "
            "autonomy and dimensional clauses of DC-SPEC-UPS-001. The rated capacity (800 kVA), overall "
            "efficiency (&gt; 94%), reliability (MTBF 150,000 hours) and ingress-protection items are "
            "offered as noted in Section 4 and are submitted for the consultant's review and "
            "disposition.", SS["Body"]),

        Paragraph("11.  Appendix A — Full Technical Datasheet", SS["H2"]),
        Paragraph(
            "The declared datasheet parameters for the offered Eaton 9395 (93PM series) unit are "
            "tabulated below. Figures are for the offered 800 kVA frame unless otherwise stated.", SS["Body"]),
        spec_table([
            ["Model / series", "Eaton 9395 (93PM series)", "Offered"],
            ["Rated capacity", "800 kVA / 800 kW (unity PF)", "Note 1 — deviation"],
            ["Topology", "Transformerless online double-conversion", "Compliant"],
            ["Classification", "VFI-SS-111 (IEC 62040-3)", "Compliant"],
            ["Efficiency (double-conv.)", "&gt; 94% at 100% load", "Note 2 — deviation"],
            ["Efficiency (ESS mode)", "&gt; 99% (optional)", "Not basis of compliance"],
            ["Input voltage / frequency", "380-415 V, 3-ph, 50 Hz", "Compliant"],
            ["Input THDi", "&lt; 3% at full load", "Compliant"],
            ["Output voltage", "400 V, 3-ph, 4-wire, 50 Hz", "Compliant"],
            ["Overload", "125% / 10 min; 150% / 1 min", "Compliant"],
            ["Reliability (MTBF)", "150,000 hours", "Note 3 — deviation"],
            ["Backup / autonomy", "10 minutes at full load", "Compliant"],
            ["Ingress protection", "Not stated", "Note 4"],
            ["Dimensions (W x D x H)", "800 x 600 x 1800 mm", "Compliant"],
        ], [50 * mm, 74 * mm, 50 * mm], header=("Parameter", "Declared value", "Position")),

        Paragraph("12.  Appendix B — Deviation Register", SS["H2"]),
        Paragraph(
            "The offered unit carries four declared deviations against DC-SPEC-UPS-001, summarised below "
            "for the consultant's disposition. Eaton requests that these be reviewed and dispositioned "
            "before purchase-order release.", SS["Body"]),
        spec_table([
            ["D1", "Capacity 800 kVA vs specified 1000 kVA", "1000 kVA frame available, +10-12 wk lead"],
            ["D2", "Efficiency &gt; 94% vs specified &gt; 96%", "ESS mode &gt; 99% available (optional)"],
            ["D3", "MTBF 150,000 h vs specified &gt; 200,000 h", "Per installed-base field data"],
            ["D4", "IP rating not stated", "To be confirmed; indoor clean environment"],
        ], [14 * mm, 78 * mm, 82 * mm], header=("Ref", "Deviation", "Vendor position")),
        Paragraph(
            "12.1  Eaton confirms that all other clauses of DC-SPEC-UPS-001 — topology, standards "
            "compliance, input and output characteristics, overload, autonomy, bypass arrangement, "
            "communications and dimensions — are met by the offered unit. The four items above are the "
            "only declared deviations.<br/>"
            "12.2  Should the consultant require full compliance on capacity, Eaton will offer the "
            "1000 kVA frame under a revised delivery programme; the efficiency, MTBF and IP-rating items "
            "will be addressed in the reissued compliance statement.", SS["Body"]),

        Paragraph("13.  Appendix C — Battery and Autonomy Datasheet", SS["H2"]),
        Paragraph(
            "13.1  The proposed battery is a VRLA arrangement configured to deliver 10 minutes of "
            "autonomy at the offered full rated load to a 1.67 V/cell end-of-discharge at 25 &deg;C, "
            "with an ageing/temperature design margin so that end-of-life autonomy remains at or above "
            "the 10-minute full-load requirement.<br/>"
            "13.2  The battery is arranged in independent parallel strings, each with its own fused "
            "disconnect, monitored for string voltage and temperature. A temperature-compensated charger "
            "restores 90% capacity within the specified recharge period.<br/>"
            "13.3  The autonomy is quoted at the offered 800 kVA rating; the battery-sizing calculation "
            "and the witnessed full-load discharge result will be provided at the factory acceptance "
            "test. An alternative lithium-iron-phosphate (LFP) battery with integral BMS can be offered "
            "on request for reduced footprint and longer design life.", SS["Body"]),

        Paragraph("14.  Appendix D — Testing, Commissioning and Documentation", SS["H2"]),
        Paragraph(
            "14.1  A witnessed factory acceptance test can be provided covering full-load heat run, "
            "efficiency measurement at 25/50/75/100% load, input distortion and power factor, output "
            "regulation and distortion, step-load response, overload, transfer tests and a full-load "
            "battery-discharge autonomy verification.<br/>"
            "14.2  Site commissioning by an Eaton factory-trained engineer includes pre-energisation "
            "checks, functional and transfer testing, a load-bank test and an integrated systems test "
            "with the standby generator and the automatic transfer scheme.<br/>"
            "14.3  Documentation provided on completion includes as-built and single-line drawings, the "
            "technical datasheet, efficiency and battery-runtime curves, IEC 62040 type-test and EMC "
            "certificates (on request), the operation and maintenance manual, the recommended spares "
            "list, the warranty certificate and the maintenance schedule.<br/>"
            "14.4  The ingress-protection statement will be issued with the reissued compliance "
            "statement to close deviation D4.", SS["Body"]),

        Paragraph("15.  Appendix E — Warranty, Spares and Service", SS["H2"]),
        Paragraph(
            "15.1  The offered unit carries a standard 24-month warranty from commissioning, extendable "
            "by service contract; batteries carry the manufacturer's pro-rata warranty consistent with "
            "the quoted design life.<br/>"
            "15.2  Eaton Power Quality Pvt. Ltd. provides nationwide service coverage, recommended "
            "commissioning and two-year spares with part numbers, spare-part availability for not less "
            "than ten years, and a 24x7 emergency-response option with an on-site attendance target "
            "consistent with the specification.<br/>"
            "15.3  A preventive-maintenance schedule (typically semi-annual) covering thermographic "
            "inspection, fan and capacitor condition, firmware currency and battery checks is offered "
            "for the warranty period and any subsequent maintenance contract.", SS["Body"]),

        Paragraph("16.  Appendix F — Detailed Product Description", SS["H2"]),
        Paragraph(
            "16.1  Rectifier. The 9395 employs an IGBT unity-power-factor rectifier drawing "
            "near-sinusoidal input current with total harmonic distortion typically below 3% at full "
            "load, with an adjustable walk-in for generator compatibility and a selectable input-current "
            "limit during battery recharge. Input power factor is near unity across the working load "
            "range.", SS["Body"]),
        Paragraph(
            "16.2  Inverter and output. The IGBT PWM inverter delivers a tightly regulated sinusoidal "
            "output at 400 V, three-phase four-wire, 50 Hz, with low voltage distortion for both linear "
            "and non-linear loads and full support for 100% non-linear load at the offered rating. Static "
            "and dynamic regulation meet the specification limits, and the unit sustains 125% for ten "
            "minutes and 150% for one minute before transfer to static bypass.", SS["Body"]),
        Paragraph(
            "16.3  Bypass arrangement. An integral continuously-rated static bypass transfers the load "
            "without break on overload or internal fault and retransfers automatically once normal "
            "conditions return. Provision for an external make-before-break maintenance bypass allows the "
            "complete unit, including the static switch, to be isolated for service with the load "
            "supported from raw mains, without interruption.", SS["Body"]),
        Paragraph(
            "16.4  Cooling and construction. The unit is forced-air cooled (front-to-top) with redundant "
            "hot-swappable fans, and is of floor-standing sheet-steel construction finished RAL 7035, "
            "within the specified maximum footprint of 800 by 600 by 1800 millimetres with front access "
            "for all service and terminations. The enclosure ingress-protection rating is to be confirmed "
            "(see Note 4 / deviation D4).", SS["Body"]),
        Paragraph(
            "16.5  Monitoring and communications. A colour touch-screen provides mimic, metering, alarms "
            "and an event log. Communications include volt-free summary contacts and Modbus TCP and SNMP "
            "over Ethernet, reporting load level, remaining autonomy, operating mode and all alarms to "
            "the BMS and DCIM. Unused services can be disabled and access is credential-based for "
            "cyber-hardening.", SS["Body"]),
        Paragraph(
            "16.6  Parallel operation. The 9395 supports parallel operation for capacity or N+1 "
            "redundancy with decentralised parallel logic, symmetrical load sharing within plus or minus "
            "5%, and isolation of any module for maintenance without load interruption, consistent with "
            "the facility concurrent-maintainability intent.", SS["Body"]),
        Paragraph(
            "16.7  Summary of offered position. The offered 9395 meets DC-SPEC-UPS-001 in all respects "
            "other than the four declared deviations: rated capacity 800 kVA (against 1000 kVA); "
            "double-conversion efficiency greater than 94% (against greater than 96%); MTBF 150,000 "
            "hours (against greater than 200,000 hours); and ingress protection not stated. The specified "
            "backup autonomy of 10 minutes at full load, the topology, standards, input and output "
            "characteristics and dimensions are all met. Eaton requests disposition of the four "
            "deviations ahead of purchase-order release.", SS["Body"]),

        Paragraph("17.  Appendix G — Installation and Interface Notes", SS["H2"]),
        Paragraph(
            "17.1  The 9395 is designed for installation in a clean, temperature-controlled indoor "
            "electrical room. Cable entry is from the top or bottom to suit the room layout, with all "
            "terminations accessible from the front. Eaton will provide setting-out, plinth-loading and "
            "termination-torque information for the installing contractor.", SS["Body"]),
        Paragraph(
            "17.2  Earthing and neutral. The unit connects to the electrical-room earth bar with a "
            "protective conductor sized for the prospective fault current. The neutral arrangement will "
            "be declared and coordinated with the upstream and downstream systems to avoid parallel "
            "neutral paths, and an emergency-power-off interface is provided for coordination with the "
            "room fire-detection system.", SS["Body"]),
        Paragraph(
            "17.3  Generator compatibility. The rectifier walk-in and input-current limit are adjustable "
            "to suit operation on the standby generator, limiting the load step and the recharge current "
            "imposed on the set. Eaton will confirm the input harmonic spectrum to support the project "
            "harmonic study on request.", SS["Body"]),
        Paragraph(
            "17.4  Maintenance access. Coordination of the front and rear maintenance clearance is "
            "required to finalise the room layout; Eaton will confirm the required clearance for the "
            "offered frame to support closure of the associated project RFI on UPS installation "
            "clearance.", SS["Body"]),

        Paragraph("18.  Appendix H — Quality, Delivery and Programme", SS["H2"]),
        Paragraph(
            "18.1  Manufacture is under a certified ISO 9001 quality-management system, with routine "
            "production tests in addition to any witnessed factory acceptance test, and inspection "
            "records traceable to the delivered serial number.", SS["Body"]),
        Paragraph(
            "18.2  Delivery programme. The offered 800 kVA frame is available on the required delivery "
            "programme. Should the consultant require the fully-compliant 1000 kVA frame, an extended "
            "lead time of approximately 10 to 12 weeks applies, which Eaton has highlighted as a "
            "critical-path consideration for the project team's decision.", SS["Body"]),
        Paragraph(
            "18.3  Packing and site storage. The unit is protected for transport and site storage "
            "against mechanical damage, moisture and dust; batteries are transported and stored per the "
            "cell manufacturer's instructions with their state of charge maintained until commissioning. "
            "On delivery the contractor should inspect for transport damage and confirm the delivered "
            "configuration against this approved submittal before positioning.", SS["Body"]),
        Paragraph(
            "18.4  Point of contact. Technical and commercial queries on this submittal should be "
            "directed to Eaton Power Quality Pvt. Ltd. sales engineering. Eaton will reissue the "
            "compliance statement resolving the four declared deviations, together with the "
            "battery-sizing calculation confirming the 10-minute full-load autonomy at the offered "
            "rating, on receipt of the consultant's direction.", SS["Body"]),

        Paragraph("19.  Appendix I — Completed Schedule of Technical Particulars", SS["H2"]),
        Paragraph(
            "The schedule below records the offered values for the Eaton 9395 against the specified "
            "particulars of DC-SPEC-UPS-001. Deviating items are marked and correspond to the deviation "
            "register of Appendix B.", SS["Body"]),
        spec_table([
            ["Rated apparent power", "1000 kVA", "800 kVA (dev.)"],
            ["Topology", "Online double-conversion", "Online double-conversion"],
            ["IEC 62040-3 class", "VFI-SS-111", "VFI-SS-111"],
            ["Efficiency at 100% load", "&gt; 96%", "&gt; 94% (dev.)"],
            ["Efficiency (ESS mode)", "n/a (option)", "&gt; 99% (option)"],
            ["Input voltage / freq.", "380-415 V, 50 Hz", "380-415 V, 50 Hz"],
            ["Input current THD", "&lt; 3%", "&lt; 3%"],
            ["Input power factor", "&ge; 0.99", "&ge; 0.99"],
            ["Output voltage", "400 V, 4-wire", "400 V, 4-wire"],
            ["Output THD (linear)", "&lt; 2%", "&lt; 2%"],
            ["Overload 125% / 150%", "10 min / 1 min", "10 min / 1 min"],
            ["Reliability (MTBF)", "&gt; 200,000 h", "150,000 h (dev.)"],
            ["Backup / autonomy", "10 min at full load", "10 min at full load"],
            ["Static bypass", "100% continuous", "100% continuous"],
            ["Parallel / N+1", "Up to 4, N+1", "Supported"],
            ["Ingress protection", "IP42 (stated)", "Not stated (dev.)"],
            ["Operating temperature", "0-40 &deg;C", "0-40 &deg;C"],
            ["Dimensions (WxDxH)", "&le; 800x600x1800 mm", "800x600x1800 mm"],
            ["Communications", "Modbus/SNMP/volt-free", "Modbus/SNMP/volt-free"],
            ["Warranty", "&ge; 24 months", "24 months"],
        ], [50 * mm, 62 * mm, 62 * mm], header=("Particular", "Specified", "Offered (Eaton 9395)")),
        Paragraph(
            "19.1  As the schedule shows, the offered unit meets the specified particulars in all "
            "respects other than the four marked deviations — rated capacity, double-conversion "
            "efficiency, MTBF and the (unstated) ingress-protection rating — which are the subject of "
            "the deviation register in Appendix B and the vendor notes in Section 4.<br/>"
            "19.2  The specified backup autonomy of 10 minutes at full load is retained; Eaton will "
            "evidence it by the battery-sizing calculation and the witnessed factory full-load discharge "
            "test at the offered rating.", SS["Body"]),

        Paragraph("20.  Appendix J — Efficiency, Losses and Environmental Data", SS["H2"]),
        Paragraph(
            "20.1  The offered unit's double-conversion efficiency is greater than 94% at full load, with "
            "the part-load efficiency and the corresponding heat rejection to the electrical room "
            "provided so that the cooling design can be validated. In Energy Saver System mode a much "
            "higher efficiency is available where site conditions permit its use, but ESS is offered only "
            "as an option and is not the basis of the declared double-conversion performance.<br/>"
            "20.2  The unit operates continuously from 0 to 40 degrees Celsius and up to 95% "
            "non-condensing relative humidity, with forced-air cooling and redundant hot-swappable fans. "
            "Audible noise is within typical electrical-room limits. The enclosure ingress-protection "
            "rating is to be confirmed and will be issued with the reissued compliance statement.<br/>"
            "20.3  Manufacture is under a certified ISO 9001 quality-management system, and the unit is "
            "constructed of powder-coated sheet steel finished RAL 7035 within the specified maximum "
            "footprint, with front access for all service and terminations.<br/>"
            "20.4  Eaton confirms that, deviations aside, the offered 9395 is fully aligned with the "
            "environmental, mechanical and quality requirements of DC-SPEC-UPS-001 and is supported by "
            "the company's nationwide service organisation.", SS["Body"]),
        Spacer(1, 6),
        Paragraph("Prepared by: A. Deshpande, Sales Engineering — Eaton Power Quality Pvt. Ltd.",
                  SS["Small"]),
    ]
    build_pdf(fp, flow)
    return fp


# --------------------------------------------------------------------------- #
# 4. Generator Submittal (Cummins C2000) — fully compliant PASS
# --------------------------------------------------------------------------- #
def gen_generator_submittal():
    fp = path("submittals", "SUBMITTAL-GEN-Cummins-C2000.pdf")
    flow = title_block(
        "SUBMITTAL-GEN-Cummins-C2000",
        "Vendor Technical Submittal — Cummins C2000 D5 Generator",
        [
            ("Project", PROJECT),
            ("Client", CLIENT),
            ("Reviewing Consultant", CONSULTANT),
            ("Vendor", "Cummins India Ltd."),
            ("Model", "Cummins C2000 D5 (QSK60-G)"),
            ("Against Specification", "DC-SPEC-GENERATOR-001"),
            ("Submittal Date", "24 January 2024"),
        ],
    )
    flow += [
        Paragraph("1.  Introduction", SS["H2"]),
        Paragraph(
            "Cummins submits the C2000 D5 standby diesel generating set for review against "
            "specification DC-SPEC-GENERATOR-001. The offered set meets or exceeds every rated "
            "parameter of the specification, as declared below.", SS["Body"]),
        Paragraph(
            "1.1  This submittal presents the declared technical data, product description, engine and "
            "alternator detail, fuel-system and autonomy basis, testing approach and warranty for the "
            "Cummins C2000 D5 (QSK60-G) generating set proposed for the facility standby power plant.<br/>"
            "1.2  The offered set is fully compliant with DC-SPEC-GENERATOR-001. Where a parameter "
            "exceeds the specification (reliability and start time), this is noted as an enhancement; no "
            "deviations from the specification are declared.<br/>"
            "1.3  The plant is offered in the N+1 configuration shown on the project single-line diagram, "
            "with paralleling controls, fuel system and controls as described below.", SS["Body"]),

        Paragraph("2.  Product Overview — Cummins C2000 D5 (QSK60-G)", SS["H2"]),
        Paragraph(
            "2.1  The C2000 D5 is a packaged standby diesel generating set powered by the Cummins "
            "QSK60-G engine driving a brushless, self-excited alternator with three-phase-sensing AVR. "
            "The set is factory-assembled, tested and supplied with an integral control and protection "
            "system.<br/>"
            "2.2  The set includes a base-frame (belly) fuel tank, engine-mounted radiator cooling, "
            "electronic isochronous governing, dual starting provisions and jacket-water heating for "
            "reliable rapid starting.<br/>"
            "2.3  Multiple sets are configured for parallel operation on a common standby bus with "
            "automatic synchronising and symmetrical load sharing, delivered in the N+1 arrangement.", SS["Body"]),

        Paragraph("3.  Declared Technical Data", SS["H2"]),
        spec_table([
            ["Rated capacity", "2000 kVA", "Compliant"],
            ["Emissions compliance", "US EPA Tier IV compliant", "Compliant"],
            ["Redundancy configuration", "N+1 (as supplied per plant layout)", "Compliant"],
            ["Emissions test standard", "BS 3456", "Compliant"],
            ["Reliability (MTBF)", "185,000 hours", "Exceeds spec"],
            ["Output voltage", "415 V, 3-phase, 50 Hz", "Compliant"],
            ["Fuel autonomy", "8 hours at full load (belly tank)", "Compliant"],
            ["Start / on-load", "&lt; 12 seconds to on-load", "Exceeds spec"],
        ], [46 * mm, 84 * mm, 44 * mm], header=("Parameter", "Declared Value", "Vendor Remark")),

        Paragraph("4.  Engine, Alternator and Governing", SS["H2"]),
        Paragraph(
            "4.1  The QSK60-G is a four-stroke, turbocharged, water-cooled, compression-ignition diesel "
            "engine certified to US EPA Tier IV, with the after-treatment required to meet Tier IV "
            "integrated into the package.<br/>"
            "4.2  The alternator is brushless and self-exciting with a three-phase sensing AVR holding "
            "output voltage within &plusmn; 1% at steady state and recovering from the specified step "
            "load within the required limits.<br/>"
            "4.3  Governing is electronic and isochronous, holding frequency within &plusmn; 0.25% at "
            "steady state. The set accepts the specified single-step load application.<br/>"
            "4.4  Rated output is 2000 kVA at 415 V, 3-phase, 50 Hz at site reference conditions, "
            "delivered without derating for the facility duty.", SS["Body"]),
        spec_table([
            ["Engine", "Cummins QSK60-G, turbocharged diesel", "Compliant"],
            ["Alternator", "Brushless, self-excited, 3-ph sensing AVR", "Compliant"],
            ["Steady-state voltage reg.", "&plusmn; 1%", "Compliant"],
            ["Frequency governing", "Isochronous, &plusmn; 0.25%", "Compliant"],
            ["Rated output", "2000 kVA, 415 V, 50 Hz", "Compliant"],
            ["Load acceptance", "100% single step (as required)", "Compliant"],
        ], [50 * mm, 84 * mm, 40 * mm], header=("Parameter", "Declared Value", "Position")),

        Paragraph("5.  Emissions, Fuel System and Autonomy", SS["H2"]),
        Paragraph(
            "5.1  The set is certified US EPA Tier IV compliant and tested per BS 3456; certified "
            "emissions and performance test reports are enclosed with this submittal.<br/>"
            "5.2  The integral base-frame (belly) tank provides a minimum of 8 hours autonomy at full "
            "load, with automatic transfer from bulk storage for extended running. The belly tank is "
            "double-skinned with leak detection and high/low level alarms.<br/>"
            "5.3  The 8-hour full-load autonomy is supported by a fuel-consumption calculation submitted "
            "for review and will be verified by witnessed run test at site.", SS["Body"]),

        Paragraph("6.  Redundancy, Controls and Protection", SS["H2"]),
        Paragraph(
            "6.1  The plant is delivered in an N+1 configuration matching the project single-line "
            "diagram, with automatic synchronising and symmetrical kW / kVAr load sharing within "
            "&plusmn; 5% across sets.<br/>"
            "6.2  Each set has a microprocessor control providing full engine and alternator protection, "
            "metering, event logging and BMS communication via volt-free contacts and Modbus TCP.<br/>"
            "6.3  The set reaches on-load condition within 12 seconds of a mains-failure signal, better "
            "than the specified 15 seconds, using dual starting batteries and jacket-water pre-heat.", SS["Body"]),

        Paragraph("7.  Reliability and Support", SS["H2"]),
        Paragraph(
            "7.1  Demonstrated field MTBF is 185,000 hours, exceeding the specified &gt; 180,000 hours, "
            "based on the installed field population of the QSK60 platform.<br/>"
            "7.2  Cummins India Ltd. provides nationwide service support, a recommended spares holding "
            "and spare-part availability well beyond 10 years, with a 24-month warranty from "
            "commissioning.", SS["Body"]),

        Paragraph("8.  Testing and Commissioning", SS["H2"]),
        Paragraph(
            "8.1  A witnessed factory acceptance test per BS 3456 / ISO 8528 demonstrates rated output, "
            "governing, voltage regulation, step-load acceptance and protection functions.<br/>"
            "8.2  Site testing includes full-load load-bank testing, 8-hour fuel-autonomy verification, "
            "black-building start within the required time, N+1 load sharing and an integrated systems "
            "test with the UPS and automatic transfer scheme.", SS["Body"]),

        Paragraph("9.  Compliance Statement", SS["H2"]),
        Paragraph(
            "Cummins confirms full compliance of the offered C2000 D5 generating set with all rated "
            "parameters of DC-SPEC-GENERATOR-001, with reliability (185,000 hours) and start time "
            "(&lt; 12 seconds) exceeding the specified requirements. Type-test certificates, Tier IV "
            "emissions certification and BS 3456 reports are enclosed.", SS["Body"]),

        Paragraph("10.  Appendix A — Full Technical Datasheet", SS["H2"]),
        Paragraph(
            "The declared datasheet parameters for the offered Cummins C2000 D5 (QSK60-G) generating set "
            "are tabulated below, at site reference conditions unless otherwise stated.", SS["Body"]),
        spec_table([
            ["Model", "Cummins C2000 D5 (QSK60-G)", "Offered"],
            ["Rated capacity", "2000 kVA (standby)", "Compliant"],
            ["Output voltage / frequency", "415 V, 3-ph, 4-wire, 50 Hz", "Compliant"],
            ["Steady-state voltage reg.", "&plusmn; 1%", "Compliant"],
            ["Frequency governing", "Isochronous, &plusmn; 0.25%", "Compliant"],
            ["Emissions compliance", "US EPA Tier IV", "Compliant"],
            ["Emissions / test standard", "BS 3456", "Compliant"],
            ["Reliability (MTBF)", "185,000 hours", "Exceeds spec"],
            ["Redundancy", "N+1 (per plant layout)", "Compliant"],
            ["Fuel autonomy", "8 hours at full load (belly tank)", "Compliant"],
            ["Start / on-load time", "&lt; 12 seconds", "Exceeds spec"],
            ["Load acceptance", "100% single step (as required)", "Compliant"],
        ], [50 * mm, 74 * mm, 50 * mm], header=("Parameter", "Declared value", "Position")),

        Paragraph("11.  Appendix B — Compliance Matrix", SS["H2"]),
        Paragraph(
            "The clause-by-clause compliance position against DC-SPEC-GENERATOR-001 is summarised below. "
            "No deviations are declared; two parameters exceed the specification.", SS["Body"]),
        spec_table([
            ["Rated capacity 2000 kVA", "2000 kVA", "COMPLY"],
            ["US EPA Tier IV emissions", "Tier IV certified", "COMPLY"],
            ["N+1 redundancy", "N+1 per layout", "COMPLY"],
            ["BS 3456 testing", "Tested / certified", "COMPLY"],
            ["MTBF &gt; 180,000 h", "185,000 h", "EXCEED"],
            ["Output 415 V, 50 Hz", "415 V, 50 Hz", "COMPLY"],
            ["Fuel autonomy 8 h full load", "8 h (belly tank)", "COMPLY"],
            ["Start &lt; 15 s to on-load", "&lt; 12 s", "EXCEED"],
        ], [82 * mm, 52 * mm, 40 * mm], header=("Specification requirement", "Declared value", "Result")),

        Paragraph("12.  Appendix C — Fuel System and Autonomy Basis", SS["H2"]),
        Paragraph(
            "12.1  The integral double-skinned belly tank, with leak detection and high/low level "
            "alarms, provides a minimum of 8 hours autonomy at full load. Automatic transfer from bulk "
            "storage supports extended running without interruption.<br/>"
            "12.2  The 8-hour autonomy is supported by a fuel-consumption calculation based on the "
            "engine's full-load specific fuel consumption and the tank working volume, submitted with "
            "this proposal and to be verified by a witnessed run test at site.<br/>"
            "12.3  The fuel system includes duplex filtration, a water separator and provision for fuel "
            "polishing, and is suitable for the locally available diesel grade. Bulk storage, bunding to "
            "110% of tank capacity and the transfer scheme are provided as part of the package or "
            "coordinated with the works by others as shown on the layout.", SS["Body"]),

        Paragraph("13.  Appendix D — Testing, Commissioning and Documentation", SS["H2"]),
        Paragraph(
            "13.1  A witnessed factory acceptance test per BS 3456 / ISO 8528 demonstrates rated output, "
            "voltage regulation, frequency governing, step-load acceptance, protection functions and a "
            "full-load heat run before dispatch.<br/>"
            "13.2  Site testing includes a full-load load-bank test, an 8-hour fuel-autonomy "
            "verification, a black-building start within the required time, N+1 synchronising and load "
            "sharing, and an integrated systems test with the UPS and the automatic transfer scheme.<br/>"
            "13.3  Documentation provided includes Tier IV emissions certification, BS 3456 test "
            "reports, general-arrangement and single-line drawings, the N+1 paralleling scheme, the "
            "fuel-autonomy calculation, the operation and maintenance manual, the recommended spares "
            "list and the warranty certificate.", SS["Body"]),

        Paragraph("14.  Appendix E — Warranty, Spares and Service", SS["H2"]),
        Paragraph(
            "14.1  The generating plant carries a 24-month warranty from commissioning. Recommended "
            "commissioning and two-year operational spares are listed with part numbers.<br/>"
            "14.2  Cummins India Ltd. provides nationwide service support, spare-part availability well "
            "beyond ten years, and defined preventive-maintenance intervals with a 24x7 emergency "
            "response.<br/>"
            "14.3  Demonstrated field MTBF of 185,000 hours and the sub-12-second start time, both "
            "exceeding the specification, reflect the maturity of the QSK60 platform in comparable "
            "standby-power installations.", SS["Body"]),

        Paragraph("15.  Appendix F — Detailed Product Description", SS["H2"]),
        Paragraph(
            "15.1  Engine. The Cummins QSK60-G is a four-stroke, turbocharged, water-cooled, "
            "compression-ignition diesel engine certified to US EPA Tier IV, with the after-treatment "
            "required for Tier IV integrated into the package and sized so as not to compromise the "
            "specified start and load-acceptance performance. Governing is electronic and isochronous, "
            "holding frequency within plus or minus 0.25% at steady state and within the specified "
            "transient limits for the required step load.", SS["Body"]),
        Paragraph(
            "15.2  Alternator and excitation. The alternator is brushless and self-exciting with a "
            "three-phase-sensing automatic voltage regulator holding output voltage within plus or minus "
            "1% at steady state and recovering from the specified step load within plus or minus 3% "
            "within three seconds. The machine is rated for the full 2000 kVA site duty at 415 V, "
            "three-phase, 50 Hz, without derating for the facility conditions.", SS["Body"]),
        Paragraph(
            "15.3  Cooling, exhaust and acoustics. Cooling is by an engine-mounted radiator sized for "
            "continuous full-load operation at the site design ambient, with intake and discharge "
            "coordinated with the plant-room or enclosure ventilation. The exhaust system includes a "
            "residential-grade silencer, flexible bellows, lagging and rain protection and discharges "
            "clear of air intakes. Where an outdoor enclosure is provided it is weatherproof and "
            "acoustically treated to meet the site boundary noise limit.", SS["Body"]),
        Paragraph(
            "15.4  Starting system. Starting is by dual, redundant battery banks with independent "
            "chargers, and jacket-water heaters maintain the engine warm and ready to start so that the "
            "set reliably reaches on-load condition within twelve seconds of a mains-failure signal, "
            "better than the fifteen-second specification requirement.", SS["Body"]),
        Paragraph(
            "15.5  Paralleling and controls. The plant is delivered in an N+1 configuration matching the "
            "project single-line diagram, with automatic synchronising, symmetrical kW and kVAr load "
            "sharing within plus or minus 5%, and load-dependent start and stop preserving the N+1 "
            "margin. Each set has a microprocessor control providing full engine and alternator "
            "protection, metering, event logging and BMS communication via volt-free contacts and Modbus "
            "TCP.", SS["Body"]),
        Paragraph(
            "15.6  Fuel system. The base-frame belly tank is double-skinned with leak detection and "
            "high/low level alarms and provides a minimum of eight hours autonomy at full load. Automatic "
            "transfer from bulk storage supports extended running, and the system includes duplex "
            "filtration and a water separator suitable for the locally available diesel grade. The "
            "eight-hour autonomy is supported by a fuel-consumption calculation submitted for review and "
            "is verified by a witnessed run test at site.", SS["Body"]),
        Paragraph(
            "15.7  Summary of offered position. The offered C2000 D5 meets or exceeds every rated "
            "parameter of DC-SPEC-GENERATOR-001: rated capacity 2000 kVA; US EPA Tier IV emissions; BS "
            "3456 testing; N+1 redundancy; output 415 V, three-phase, 50 Hz; eight hours fuel autonomy at "
            "full load; demonstrated MTBF of 185,000 hours (exceeding the specified greater-than-180,000 "
            "hours); and a start-to-on-load time under twelve seconds (better than the specified fifteen "
            "seconds). No deviations are declared.", SS["Body"]),

        Paragraph("16.  Appendix G — Installation and Interface Notes", SS["H2"]),
        Paragraph(
            "16.1  Sets are mounted on anti-vibration mounts on a level plinth designed for the static "
            "and dynamic loads, with the maintenance clearances shown on the plant-room layout. "
            "Installation follows the manufacturer's instructions, NFPA 110 and the project earthing "
            "specification, and Cummins provides plinth-loading, anchoring and termination details for "
            "the installing contractor.", SS["Body"]),
        Paragraph(
            "16.2  Electrical interface. The set connects to the standby bus through the paralleling "
            "switchgear, with earthing and neutral arrangement declared and coordinated with the site "
            "system. Automatic mains-failure detection initiates the start sequence, and the set "
            "synchronises and shares load automatically on the common standby bus in the N+1 "
            "arrangement.", SS["Body"]),
        Paragraph(
            "16.3  Cooling and exhaust interface. Radiator air intake and discharge, and the exhaust "
            "route with its silencer and after-treatment, are coordinated with the plant-room or "
            "enclosure ventilation and the building services to avoid recirculation and to meet the "
            "boundary noise limit.", SS["Body"]),
        Paragraph(
            "16.4  Fuel interface. The belly tank is replenished by automatic transfer from bulk "
            "storage; bunding, leak detection and level alarms are coordinated with the site fuel system "
            "and reported to the BMS. The eight-hour full-load autonomy is maintained at the N "
            "configuration.", SS["Body"]),

        Paragraph("17.  Appendix H — Quality, Delivery and Support", SS["H2"]),
        Paragraph(
            "17.1  The generating sets are manufactured under a certified ISO 9001 quality-management "
            "system with inspection and test records traceable to each set. Routine production tests are "
            "carried out in addition to the witnessed factory acceptance test.", SS["Body"]),
        Paragraph(
            "17.2  Delivery and programme. The offered sets are available on a delivery programme "
            "consistent with the project requirement; Cummins will confirm the firm delivery date on "
            "receipt of the consultant's approval of this submittal and release of the purchase order.", SS["Body"]),
        Paragraph(
            "17.3  Service and support. Cummins India Ltd. provides nationwide service coverage, a "
            "recommended commissioning and two-year spares holding with part numbers, spare-part "
            "availability well beyond ten years, defined preventive-maintenance intervals and a 24x7 "
            "emergency-response capability, backed by the 24-month warranty from commissioning.", SS["Body"]),
        Paragraph(
            "17.4  Point of contact. Technical and commercial queries on this submittal should be "
            "directed to the Cummins India Ltd. power-generation business. All enclosed certificates — "
            "US EPA Tier IV emissions, BS 3456 test reports and type-test certificates — are available "
            "for the consultant's verification to support prompt approval and release of the generator "
            "purchase order.", SS["Body"]),

        Paragraph("18.  Appendix I — Completed Schedule of Technical Particulars", SS["H2"]),
        Paragraph(
            "The schedule below records the offered values for the Cummins C2000 D5 against the specified "
            "particulars of DC-SPEC-GENERATOR-001. No deviations are declared; exceeding items are "
            "marked.", SS["Body"]),
        spec_table([
            ["Rated capacity", "2000 kVA", "2000 kVA"],
            ["Output voltage", "415 V, 3-phase", "415 V, 3-phase"],
            ["Output frequency", "50 Hz", "50 Hz"],
            ["Steady-state voltage reg.", "&plusmn; 1%", "&plusmn; 1%"],
            ["Transient voltage dip", "&le; 15%, recover &lt; 3 s", "&le; 15%, &lt; 3 s"],
            ["Frequency governing", "Isochronous", "Isochronous &plusmn; 0.25%"],
            ["Emissions compliance", "US EPA Tier IV", "US EPA Tier IV"],
            ["Emissions / test standard", "BS 3456", "BS 3456"],
            ["Reliability (MTBF)", "&gt; 180,000 h", "185,000 h (exceeds)"],
            ["Redundancy", "N+1", "N+1"],
            ["Load sharing accuracy", "&plusmn; 5%", "&plusmn; 5%"],
            ["Fuel autonomy", "8 h at full load", "8 h at full load"],
            ["Start / on-load time", "&lt; 15 s", "&lt; 12 s (exceeds)"],
            ["Load acceptance", "100% single step", "100% single step"],
            ["Starting system", "Dual / redundant", "Dual redundant + heaters"],
            ["Governor type", "Electronic", "Electronic isochronous"],
            ["Alternator type", "Brushless, self-excited", "Brushless, self-excited"],
            ["Cooling", "Radiator, full-load rated", "Radiator, full-load rated"],
            ["Communications", "Volt-free + Modbus TCP", "Volt-free + Modbus TCP"],
            ["Warranty", "&ge; 24 months", "24 months"],
        ], [50 * mm, 56 * mm, 68 * mm], header=("Particular", "Specified", "Offered (C2000 D5)")),
        Paragraph(
            "18.1  As the schedule confirms, the offered C2000 D5 meets every specified particular, with "
            "reliability (185,000 hours against greater-than-180,000 hours) and start time (under 12 "
            "seconds against 15 seconds) exceeding the specification.<br/>"
            "18.2  All enclosed certificates — US EPA Tier IV emissions, BS 3456 test reports and "
            "type-test certificates — are available for the consultant's verification, and Cummins is "
            "ready to proceed on approval of this submittal and release of the generator purchase "
            "order.", SS["Body"]),

        Paragraph("19.  Appendix J — Engine and Alternator Technical Data", SS["H2"]),
        Paragraph(
            "The principal engine and alternator data for the offered C2000 D5 (QSK60-G) are tabulated "
            "below for the consultant's record. Figures are at the site standby rating.", SS["Body"]),
        spec_table([
            ["Engine model", "Cummins QSK60-G", "Turbocharged diesel"],
            ["Cylinders / configuration", "16-cylinder Vee", "Four-stroke"],
            ["Aspiration", "Turbocharged, after-cooled", "Tier IV"],
            ["Emissions certification", "US EPA Tier IV", "Certified"],
            ["Governing", "Electronic isochronous", "&plusmn; 0.25%"],
            ["Alternator", "Brushless, self-excited", "3-ph sensing AVR"],
            ["Voltage regulation", "&plusmn; 1% steady state", "Compliant"],
            ["Insulation class", "Class H", "Compliant"],
            ["Cooling", "Engine-mounted radiator", "Full-load rated"],
            ["Starting", "Dual redundant batteries", "+ jacket heaters"],
        ], [50 * mm, 62 * mm, 62 * mm], header=("Parameter", "Value", "Note")),
        Paragraph(
            "19.1  The QSK60 platform is widely deployed in standby data-centre applications and provides "
            "the reliability and rapid-start characteristics required for this facility. The engine and "
            "alternator are matched and factory-tested as a package, and the after-treatment required "
            "for Tier IV compliance is integrated without compromising the sub-12-second start "
            "performance.<br/>"
            "19.2  The alternator is sized so that the specified single-step load application is accepted "
            "within the declared transient voltage and frequency limits, with recovery to steady state "
            "within the specified time. Winding temperature is monitored and protected.<br/>"
            "19.3  The paralleling controls provide automatic synchronising and symmetrical load sharing "
            "across sets on the common standby bus, with load-dependent start and stop preserving the "
            "N+1 margin at all times.", SS["Body"]),

        Paragraph("20.  Appendix K — Environmental, Acoustic and Site Data", SS["H2"]),
        Paragraph(
            "20.1  The generating sets are rated for continuous full-load operation at the site design "
            "ambient without derating. Radiator air intake and discharge are coordinated with the "
            "plant-room or enclosure ventilation to prevent recirculation, and the exhaust discharges "
            "clear of air intakes and occupied areas.<br/>"
            "20.2  Where an outdoor weatherproof enclosure is provided, it is acoustically treated to "
            "meet the site boundary noise limit and provides safe internal access for routine "
            "maintenance. Vibration is isolated at the set mountings so that dynamic loads transmitted to "
            "the plinth are within the structural design allowance.<br/>"
            "20.3  Fuel, oil and coolant specifications are stated in the operation and maintenance "
            "manual; the fuel system is suitable for the locally available diesel grade, with duplex "
            "filtration and water separation to protect the injection system.<br/>"
            "20.4  All environmental and emissions data, together with the Tier IV certification and the "
            "BS 3456 test reports, are enclosed for the consultant's verification and support prompt "
            "approval of this fully-compliant submittal.", SS["Body"]),
        Paragraph(
            "20.5  Maintenance and life-cycle. Cummins provides a defined preventive-maintenance "
            "programme covering engine oil and filter service, coolant and fuel-system checks, battery "
            "and charger inspection, and periodic on-load testing. Service intervals are stated in the "
            "operation and maintenance manual, and genuine parts and factory-trained technicians are "
            "available nationwide throughout the plant's service life.<br/>"
            "20.6  Load testing and reporting. A resistive load bank connection is provided so that the "
            "plant can be periodically tested on load without relying on the facility load, and the test "
            "results are logged by the controller and reported to the building management system for the "
            "facility's compliance records.<br/>"
            "20.7  Conclusion. The offered Cummins C2000 D5 generating set fully satisfies "
            "DC-SPEC-GENERATOR-001, exceeds the specification on reliability and start time, carries no "
            "declared deviations, and is offered complete with the certification, testing and support "
            "described in this submittal.", SS["Body"]),

        Paragraph("21.  Appendix L — Scope of Supply and Exclusions", SS["H2"]),
        Paragraph(
            "21.1  The scope of supply for each generating set includes the diesel engine and alternator "
            "assembled on a common base-frame, the base-frame belly fuel tank, the engine-mounted "
            "radiator cooling system, the exhaust silencer and flexible connections, the starting system "
            "with dual batteries and chargers, the jacket-water heater, the acoustic enclosure or "
            "plant-room installation package, the microprocessor control and protection system, and the "
            "paralleling interface to the standby switchgear.<br/>"
            "21.2  Also included are commissioning by a factory-trained engineer, the witnessed factory "
            "and site acceptance tests, the operation and maintenance documentation, the recommended "
            "spares list, and operator training, together with the Tier IV emissions certification and "
            "the BS 3456 and type-test certificates.<br/>"
            "21.3  Items by others, coordinated at the interfaces identified in this submittal, typically "
            "include the bulk fuel storage and its transfer pipework beyond the package terminal points, "
            "the standby switchgear and its protection, the building or civil works for the plant room "
            "or enclosure foundations, and the connection to the facility earthing system. These "
            "interfaces are clearly defined so that responsibilities are unambiguous.<br/>"
            "21.4  Cummins will confirm the final terminal points and interface schedule on approval of "
            "this submittal, and will coordinate with the electrical and civil contractors to align the "
            "generator installation with the project programme and the N+1 plant layout.", SS["Body"]),
        Spacer(1, 6),
        Paragraph("Prepared by: R. Nair, Power Generation Business — Cummins India Ltd.", SS["Small"]),
    ]
    build_pdf(fp, flow)
    return fp


# --------------------------------------------------------------------------- #
# XLSX helpers (openpyxl)
# --------------------------------------------------------------------------- #
THIN = Side(style="thin", color="C7D2DE")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="0B3D6E")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=10)
RISK_FILL = PatternFill("solid", fgColor="FBE0E0")     # light red for risk rows
WARN_FILL = PatternFill("solid", fgColor="FFF3CD")     # amber
ALT_FILL = PatternFill("solid", fgColor="F2F6FA")


def style_header(ws, ncols, row=1):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = 28
    # Use a string coord — ws.cell(...) would instantiate an empty row and
    # shift appended data down by one.
    ws.freeze_panes = f"A{row + 1}"


# --------------------------------------------------------------------------- #
# 5. Project Schedule — PROJECT-SCHEDULE-Q1.xlsx  (30 activities, 4 delayed)
# --------------------------------------------------------------------------- #
def gen_schedule():
    fp = path("schedules", "PROJECT-SCHEDULE-Q1.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "Q1 Schedule"

    headers = ["task_id", "task_name", "planned_start", "planned_finish",
               "actual_finish", "lag_days", "risk_score", "dependency"]
    ws.append(headers)
    style_header(ws, len(headers))

    base = date(2024, 1, 8)

    # (name, start_offset, duration_days, lag_days, dependency, actual_done)
    activities = [
        ("Site mobilisation & handover", 0, 5, 0, "-", True),
        ("Electrical room civil works", 5, 20, 0, "Site mobilisation & handover", True),
        ("Grounding & earthing installation", 12, 10, 0, "Electrical room civil works", True),
        ("Main LV switchboard delivery", 15, 10, 21, "Electrical room civil works", False),   # DELAY +21
        ("Main LV switchboard installation", 25, 12, 0, "Main LV switchboard delivery", False),
        ("UPS procurement & delivery", 18, 20, 0, "-", None),                                  # PENDING
        ("UPS installation", 40, 8, 0, "UPS procurement & delivery", None),
        ("UPS commissioning", 48, 5, 0, "UPS installation", None),
        ("Standby generator procurement", 14, 25, 0, "-", True),
        ("Generator vendor approval", 20, 6, 0, "Standby generator procurement", None),        # DELAY approval
        ("Generator installation", 40, 10, 0, "Generator vendor approval", None),
        ("Generator commissioning", 52, 6, 0, "Generator installation", None),
        ("Cooling plant (CRAC) procurement", 16, 22, 0, "-", True),
        ("Cooling install (CRAC units)", 42, 12, 0, "Chilled water piping", None),             # BLOCKED
        ("Chilled water piping", 30, 18, 0, "Electrical room civil works", False),
        ("PDU procurement & delivery", 20, 18, 0, "-", True),
        ("PDU installation", 46, 8, 0, "PDU procurement & delivery", None),
        ("Busway / busduct installation", 44, 10, 0, "Main LV switchboard installation", None),
        ("Fire detection & VESDA install", 35, 12, 0, "Electrical room civil works", True),
        ("Fire suppression (clean agent)", 47, 10, 0, "Fire detection & VESDA install", None),
        ("Structured cabling backbone", 38, 15, 0, "Electrical room civil works", True),
        ("BMS controller installation", 50, 12, 0, "Cooling install (CRAC units)", None),
        ("BMS integration & points test", 62, 10, 0, "BMS controller installation", None),
        ("Raised floor installation", 25, 14, 0, "Electrical room civil works", True),
        ("Containment (hot/cold aisle)", 55, 8, 0, "Raised floor installation", None),
        ("Lighting & small power", 40, 10, 0, "Electrical room civil works", True),
        ("Access control & CCTV", 48, 10, 0, "Structured cabling backbone", None),
        ("IST — integrated systems test", 72, 8, 0, "BMS integration & points test", None),
        ("Client witness testing", 80, 5, 0, "IST — integrated systems test", None),
        ("Handover & documentation", 85, 5, 0, "Client witness testing", None),
    ]

    def risk_for(lag, dependency, actual, name):
        if lag >= 21:
            return 0.92
        if "blocked" in name.lower():
            return 0.85
        if actual is None and dependency != "-":
            return round(0.45 + (len(name) % 5) * 0.05, 2)
        if actual is True:
            return round(0.10 + (len(name) % 3) * 0.03, 2)
        return 0.55

    # explicit high-risk overrides for the 4 flagged rows
    high_risk_tasks = {
        "Main LV switchboard delivery": (0.92, "Switchgear delivery slipped 3 weeks — on critical path"),
        "Cooling install (CRAC units)": (0.85, "Blocked — awaiting chilled water piping completion"),
        "UPS procurement & delivery": (0.78, "Procurement pending — PO not yet released"),
        "Generator vendor approval": (0.74, "Vendor approval delayed at consultant review"),
    }

    for i, (name, so, dur, lag, dep, actual) in enumerate(activities, start=1):
        ps = base + timedelta(days=so)
        pf = ps + timedelta(days=dur)
        if actual is True:
            af = pf + timedelta(days=lag)
            af_val = af
        elif actual is False:
            af_val = None  # not finished but overdue / in progress
        else:
            af_val = None

        if name in high_risk_tasks:
            rs = high_risk_tasks[name][0]
        else:
            rs = risk_for(lag, dep, actual, name)

        row = [f"A{i:03d}", name, ps, pf, af_val, lag, rs, dep]
        ws.append(row)
        r = ws.max_row
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center",
                                       horizontal="center" if c in (1, 3, 4, 5, 6, 7) else "left")
        # date formats
        for c in (3, 4, 5):
            ws.cell(row=r, column=c).number_format = "dd-mmm-yyyy"
        ws.cell(row=r, column=7).number_format = "0.00"

        # colour risk rows
        if name in high_risk_tasks:
            fill = RISK_FILL
        elif rs >= 0.6:
            fill = WARN_FILL
        elif r % 2 == 0:
            fill = ALT_FILL
        else:
            fill = None
        if fill:
            for c in range(1, len(headers) + 1):
                ws.cell(row=r, column=c).fill = fill

    widths = [9, 34, 15, 15, 15, 10, 11, 34]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # legend / notes sheet
    notes = wb.create_sheet("Notes")
    notes["A1"] = f"{PROJECT} — Q1 Construction Schedule"
    notes["A1"].font = Font(bold=True, size=12, color="0B3D6E")
    notes["A3"] = "Client:"; notes["B3"] = CLIENT
    notes["A4"] = "Consultant:"; notes["B4"] = CONSULTANT
    notes["A6"] = "Flagged risk activities (risk_score >= 0.70):"
    notes["A6"].font = Font(bold=True)
    r = 7
    for tname, (score, reason) in high_risk_tasks.items():
        notes[f"A{r}"] = tname
        notes[f"B{r}"] = f"risk {score}"
        notes[f"C{r}"] = reason
        r += 1
    notes.column_dimensions["A"].width = 32
    notes.column_dimensions["B"].width = 12
    notes.column_dimensions["C"].width = 60

    wb.save(fp)
    return fp


# --------------------------------------------------------------------------- #
# 6. RFI Log — RFI-LOG-2024.xlsx  (50 rows, RFI-031 = UPS clearance OPEN)
# --------------------------------------------------------------------------- #
def gen_rfi_log():
    fp = path("rfi", "RFI-LOG-2024.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "RFI Log 2024"

    headers = ["rfi_id", "date_raised", "discipline", "question", "response",
               "status", "responsible_party", "due_date"]
    ws.append(headers)
    style_header(ws, len(headers))

    disciplines = ["Electrical", "Mechanical", "Civil"]
    parties = {
        "Electrical": ["Jacobs Engineering (MEP)", "Eaton Power Quality", "L&T Electrical", "Cummins India"],
        "Mechanical": ["Jacobs Engineering (Mech)", "Blue Star (HVAC)", "Voltas Cooling", "Schneider CRAC"],
        "Civil": ["Jacobs Engineering (Civil)", "Shapoorji Pallonji", "AECOM Structures"],
    }

    # question banks per discipline (realistic EPC content)
    q_bank = {
        "Electrical": [
            "Confirm cable tray routing above main LV switchboard for Zone {z}.",
            "Clarify earthing conductor size for the {z} kVA transformer neutral.",
            "Advise acceptable short-circuit withstand for the LV busway section {z}.",
            "Confirm UPS output distribution board schedule for level {z}.",
            "Provide breaker coordination study for feeder F-{z}.",
            "Clarify generator neutral earthing arrangement for set {z}.",
            "Confirm lightning protection down-conductor spacing on grid {z}.",
        ],
        "Mechanical": [
            "Confirm chilled water flow rate to CRAC unit {z}.",
            "Advise condensate drain routing for cooling unit {z}.",
            "Clarify hot-aisle containment clearance to ceiling on level {z}.",
            "Confirm pipe insulation thickness for chilled water riser {z}.",
            "Provide valve schedule for the cooling plant header {z}.",
            "Clarify VESDA sampling pipe layout in room {z}.",
        ],
        "Civil": [
            "Confirm floor loading capacity for battery room {z}.",
            "Clarify plinth height for outdoor generator {z}.",
            "Advise waterproofing detail at cable trench {z}.",
            "Confirm rebar cover for the transformer plinth {z}.",
            "Provide setting-out dimensions for equipment pad {z}.",
        ],
    }
    resp_bank = [
        "Refer to revised drawing issued; proceed as marked.",
        "Confirmed as per specification clause; no change required.",
        "Design updated — see attached sketch SK-{n}.",
        "Approved with comment: coordinate with adjacent trade.",
        "Value confirmed by consultant; update as-built accordingly.",
    ]

    base = date(2024, 1, 5)
    rows = []
    for i in range(1, 51):
        disc = disciplines[(i * 7) % 3]
        raised = base + timedelta(days=(i * 2) % 75)
        due = raised + timedelta(days=14)
        qz = (i % 6) + 1
        question = q_bank[disc][i % len(q_bank[disc])].format(z=qz * 50 if disc == "Electrical" and "kVA" in q_bank[disc][i % len(q_bank[disc])] else qz)
        party = parties[disc][i % len(parties[disc])]

        # status distribution: ~64% closed, rest open/in-review
        if i % 7 == 0:
            status = "OPEN"
        elif i % 5 == 0:
            status = "IN REVIEW"
        else:
            status = "CLOSED"

        if status == "CLOSED":
            response = resp_bank[i % len(resp_bank)].format(n=100 + i)
        elif status == "IN REVIEW":
            response = "Under review by consultant."
        else:
            response = "Response pending."

        rows.append([f"RFI-{i:03d}", raised, disc, question, response, status, party, due])

    # --- Inject the demo-critical RFI-031: UPS installation clearance, OPEN ---
    rows[30] = [
        "RFI-031",
        date(2024, 2, 12),
        "Electrical",
        "Confirm minimum front and rear maintenance clearance required for the UPS "
        "installation in the electrical room. Current layout shows 800 mm front clearance; "
        "vendor drawing implies 1000 mm is required for the Eaton 9395 frame. Please advise.",
        "Response pending — awaiting consultant confirmation and updated room layout.",
        "OPEN",
        "Jacobs Engineering (MEP)",
        date(2024, 2, 26),
    ]

    for row in rows:
        ws.append(row)
        r = ws.max_row
        status = row[5]
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(c in (4, 5)),
                                       horizontal="center" if c in (1, 2, 3, 6, 8) else "left")
        for c in (2, 8):
            ws.cell(row=r, column=c).number_format = "dd-mmm-yyyy"

        if row[0] == "RFI-031":
            fill = PatternFill("solid", fgColor="FBE0E0")     # highlight demo RFI
        elif status == "OPEN":
            fill = PatternFill("solid", fgColor="FFF3CD")
        elif status == "IN REVIEW":
            fill = PatternFill("solid", fgColor="E8EEF5")
        elif r % 2 == 0:
            fill = ALT_FILL
        else:
            fill = None
        if fill:
            for c in range(1, len(headers) + 1):
                ws.cell(row=r, column=c).fill = fill

    widths = [10, 14, 13, 58, 42, 12, 26, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    wb.save(fp)
    return fp


# --------------------------------------------------------------------------- #
# 7. Meeting Minutes — MEETING-MINUTES-003.pdf  (2 pages, procurement review)
# --------------------------------------------------------------------------- #
def gen_minutes():
    fp = path("minutes", "MEETING-MINUTES-003.pdf")
    flow = title_block(
        "MEETING-MINUTES-003",
        "Minutes of Meeting — Procurement Review No. 3",
        [
            ("Project", PROJECT),
            ("Client", CLIENT),
            ("Consultant", CONSULTANT),
            ("Meeting Date", "15 January 2024"),
            ("Location", "Site Project Office, Navi Mumbai"),
            ("Minutes Ref", "MEETING-MINUTES-003"),
        ],
    )

    attendees = [
        ["S. Iyer", "Project Director", CLIENT],
        ["M. Rao", "Lead MEP Engineer", CONSULTANT],
        ["P. Kulkarni", "Procurement Manager", CLIENT],
        ["A. Deshpande", "Sales Engineer", "Eaton Power Quality"],
        ["R. Nair", "Power Gen Business", "Cummins India"],
    ]
    att_tbl = spec_table(attendees, [40 * mm, 60 * mm, 74 * mm],
                         header=("Name", "Role", "Organisation"))

    flow += [
        Paragraph("1.  Attendees", SS["H2"]),
        att_tbl,
        Spacer(1, 6),
        Paragraph("2.  Purpose", SS["H2"]),
        Paragraph(
            "Review of critical-equipment procurement status for the data centre, with focus on the "
            "UPS and standby generator packages, outstanding vendor approvals, and impact on the Q1 "
            "construction schedule.", SS["Body"]),
        Paragraph(
            "2.1  This is the third procurement review meeting for the project. The agenda covered "
            "confirmation of the previous minutes, the status of the UPS submittal against specification "
            "DC-SPEC-UPS-001, the status of the standby generator submittal against "
            "DC-SPEC-GENERATOR-001, open RFIs affecting installation, and the resulting impact on the "
            "Q1 construction programme.<br/>"
            "2.2  The minutes of Procurement Review No. 2 were confirmed as a true record with no "
            "corrections. Actions carried forward from that meeting relating to the main LV switchboard "
            "delivery and the chilled-water piping sequence are addressed under Sections 5 and 6 below.", SS["Body"]),

        Paragraph("3.  Discussion — UPS Package (Eaton)", SS["H2"]),
        Paragraph(
            "3.1  Eaton confirmed submittal SUBMITTAL-UPS-Eaton-9395 has been issued against spec "
            "DC-SPEC-UPS-001. The consultant noted the offered frame is 800 kVA against the specified "
            "1000 kVA and flagged this as a critical deviation requiring resolution before any PO is "
            "released.<br/>"
            "3.2  Eaton advised that the 1000 kVA frame carries an extended lead time of approximately "
            "10-12 weeks, which places UPS delivery on the project critical path.<br/>"
            "3.3  The consultant further noted the submittal does not state an ingress-protection (IP) "
            "rating and declares efficiency of &gt; 94% against the specified &gt; 96%. Eaton to reissue "
            "the compliance statement.<br/>"
            "3.4  RFI-031 concerning UPS maintenance clearance remains OPEN; the MEP team to confirm "
            "the required front/rear clearance and update the electrical room layout.", SS["Body"]),
        Paragraph(
            "3.5  The consultant summarised the three critical deviations on the UPS submittal for the "
            "record: (a) rated capacity offered at 800 kVA against the specified 1000 kVA; (b) declared "
            "double-conversion efficiency of greater than 94% against the specified greater than 96%; "
            "and (c) no ingress-protection (IP) rating stated. The reliability figure (MTBF 150,000 "
            "hours against the specified greater than 200,000 hours) was also noted as a deviation to be "
            "addressed in the reissued compliance statement.<br/>"
            "3.6  The client's procurement manager confirmed that no purchase order will be released for "
            "the UPS until the capacity deviation is formally dispositioned by the consultant. The "
            "options discussed were: accept the 800 kVA frame with a documented derogation and revised "
            "load allocation, or require the 1000 kVA frame and absorb the 10-12 week lead-time impact "
            "on the critical path.<br/>"
            "3.7  Eaton undertook to reissue the submittal compliance statement resolving the capacity, "
            "efficiency, IP-rating and MTBF items, and to provide the battery-autonomy calculation "
            "confirming the specified 10 minutes at full load is retained at the offered rating.", SS["Body"]),

        Paragraph("4.  Discussion — Generator Package (Cummins)", SS["H2"]),
        Paragraph(
            "4.1  Cummins confirmed the C2000 D5 submittal is fully compliant with DC-SPEC-GENERATOR-001, "
            "including US EPA Tier IV emissions and BS 3456 testing.<br/>"
            "4.2  Formal consultant approval of the Cummins submittal is pending final review of the "
            "type-test certificates; approval is currently delayed and holding release of the "
            "generator PO.<br/>"
            "4.3  Client requested the generator approval be expedited to protect the installation "
            "window.", SS["Body"]),
        Paragraph(
            "4.4  It was noted that the Cummins submittal declares reliability of 185,000 hours and a "
            "start-to-on-load time of under 12 seconds, both exceeding the specification, and confirms "
            "the N+1 configuration matching the project single-line diagram. No technical deviations "
            "were identified; the only outstanding item is the consultant's completion of the type-test "
            "certificate review.<br/>"
            "4.5  The consultant committed to complete the certificate review and issue the generator "
            "submittal approval within the current week to release the generator purchase order and "
            "protect the installation window.", SS["Body"]),

        Paragraph("5.  Schedule Impact", SS["H2"]),
        Paragraph(
            "The main LV switchboard delivery has slipped by three weeks and remains on the critical "
            "path. Combined with the UPS frame decision and the pending generator approval, the team "
            "assessed a medium-to-high risk to the Q1 milestone. Cooling (CRAC) installation is "
            "currently blocked pending completion of chilled water piping.", SS["Body"]),
        Paragraph(
            "5.1  The three-week slip on the main LV switchboard delivery was reviewed against the "
            "critical path. Because switchboard installation precedes busway, PDU and UPS output "
            "distribution works, the slip cascades into several downstream activities. The client "
            "requested a recovery plan from the supplier.<br/>"
            "5.2  Cooling (CRAC) installation remains blocked pending completion of the chilled-water "
            "piping. The mechanical contractor was asked to accelerate the piping to release the CRAC "
            "installation front.<br/>"
            "5.3  The UPS frame decision (800 vs 1000 kVA) and the pending generator approval were "
            "identified as the two procurement items with the greatest potential to move the Q1 "
            "milestone. The team agreed to track both as high-risk items on the schedule until closed.", SS["Body"]),

        Paragraph("6.  Action Items", SS["H2"]),
        _action_items_table(),

        Spacer(1, 8),
        Paragraph("7.  Risks and Decisions Register", SS["H2"]),
        Paragraph(
            "7.1  DECISION: No UPS purchase order to be released until the 800 vs 1000 kVA capacity "
            "deviation is dispositioned by the consultant (owner: P. Kulkarni).<br/>"
            "7.2  DECISION: Generator submittal approval to be issued this week subject to type-test "
            "certificate review (owner: M. Rao).<br/>"
            "7.3  RISK: Main LV switchboard three-week slip on the critical path — recovery plan "
            "required (high).<br/>"
            "7.4  RISK: CRAC installation blocked by chilled-water piping — mechanical to accelerate "
            "(medium-high).<br/>"
            "7.5  RISK: UPS delivery lead time if the 1000 kVA frame is required — 10-12 weeks, on the "
            "critical path (high).", SS["Body"]),

        Paragraph("8.  Review of Previous Actions (Review No. 2)", SS["H2"]),
        Paragraph(
            "8.1  The action to obtain the Eaton UPS submittal against DC-SPEC-UPS-001 is CLOSED — the "
            "submittal SUBMITTAL-UPS-Eaton-9395 has been received and is the subject of Section 3.<br/>"
            "8.2  The action to obtain the Cummins generator submittal is CLOSED — the C2000 D5 "
            "submittal has been received and reviewed as fully compliant, subject only to the type-test "
            "certificate check (Section 4).<br/>"
            "8.3  The action to expedite the main LV switchboard delivery remains OPEN and is escalated "
            "under Section 5; the reported slip is now confirmed at three weeks on the critical path.<br/>"
            "8.4  The action to sequence chilled-water piping ahead of CRAC installation remains OPEN; "
            "the CRAC front is currently blocked (Section 5) and is carried into the actions below.", SS["Body"]),

        Paragraph("9.  Commercial and Procurement Status", SS["H2"]),
        Paragraph(
            "9.1  The procurement manager reported that long-lead electrical equipment is the principal "
            "driver of the Q1 programme risk. The UPS purchase order is on hold pending disposition of "
            "the 800 vs 1000 kVA capacity deviation, and the generator purchase order is on hold pending "
            "the consultant's submittal approval.<br/>"
            "9.2  The client confirmed that budget provision exists for the 1000 kVA UPS frame should "
            "the consultant require full compliance on capacity, but noted the 10-12 week lead-time "
            "impact would need to be recovered elsewhere in the programme.<br/>"
            "9.3  It was agreed that the reissued Eaton compliance statement and the consultant's "
            "generator approval are the two gating items for release of the respective purchase orders, "
            "and both are reflected in the action items and the risks register.", SS["Body"]),

        Paragraph("10.  Any Other Business", SS["H2"]),
        Paragraph(
            "10.1  The MEP lead noted that RFI-031 (UPS maintenance clearance) must be closed before the "
            "electrical room layout can be finalised, as the required front/rear clearance affects the "
            "UPS position and cable routing.<br/>"
            "10.2  Health, safety and environment: no reportable incidents since the previous review. "
            "Permit-to-work procedures for electrical energisation were reconfirmed.<br/>"
            "10.3  The next integrated programme update will incorporate the UPS frame decision, the "
            "generator approval date and the LV switchboard recovery plan once received.", SS["Body"]),

        Paragraph("11.  Technical Clarifications Recorded", SS["H2"]),
        Paragraph(
            "11.1  UPS autonomy. Eaton confirmed that the offered unit retains the specified battery "
            "backup duration of 10 minutes at full load, and that the battery-sizing calculation and the "
            "witnessed factory full-load discharge test would be provided to evidence this at the offered "
            "rating. The consultant accepted that autonomy is not in deviation, but reiterated that the "
            "800 kVA capacity, the greater-than-94% efficiency (against greater-than-96%), the 150,000 "
            "hour MTBF (against greater-than-200,000 hours) and the absent IP rating remain open items.<br/>"
            "11.2  Generator emissions and testing. Cummins confirmed the C2000 D5 is US EPA Tier IV "
            "certified and BS 3456 tested, with the type-test certificates enclosed for the consultant's "
            "verification. The N+1 configuration matches the project single-line diagram and the declared "
            "MTBF of 185,000 hours and sub-12-second start time exceed the specification.<br/>"
            "11.3  Interfaces. Both vendors confirmed that their equipment provides the volt-free and "
            "Modbus TCP signals required for BMS integration, including running / on-load, common fault "
            "and, for the UPS, on-battery, on-bypass and remaining-autonomy indications.", SS["Body"]),

        Paragraph("12.  Cost and Programme Sensitivity", SS["H2"]),
        Paragraph(
            "12.1  The team reviewed the programme sensitivity of the UPS frame decision. Retaining the "
            "specified 1000 kVA frame protects compliance but introduces an approximately 10-12 week "
            "lead-time on UPS delivery, which sits on the critical path behind the main LV switchboard. "
            "Accepting the 800 kVA frame would require a documented derogation and a revised critical-"
            "load allocation, which the consultant has not agreed.<br/>"
            "12.2  The generator approval is not expected to carry a cost impact but is holding the "
            "generator purchase order; the consultant's commitment to issue approval this week removes "
            "that item from the critical path if met.<br/>"
            "12.3  The team agreed that the combined effect of the LV switchboard slip, the UPS frame "
            "decision and the CRAC blockage represents the principal threat to the Q1 milestone and will "
            "be tracked weekly until each item is closed.", SS["Body"]),

        Paragraph("13.  Schedule and Milestone Review", SS["H2"]),
        Paragraph(
            "13.1  The team reviewed the Q1 construction schedule (PROJECT-SCHEDULE-Q1) against the "
            "critical path. The main LV switchboard delivery, now confirmed three weeks late, was "
            "highlighted as the current top schedule risk because switchboard installation precedes "
            "busway, PDU and UPS output distribution works.<br/>"
            "13.2  UPS procurement and delivery remain pending release of the purchase order and are "
            "therefore shown as not started; the team noted this activity will move onto the critical "
            "path if the 1000 kVA frame is required with its 10-12 week lead time.<br/>"
            "13.3  Generator vendor approval is shown as delayed at consultant review and is to be "
            "cleared this week. Cooling (CRAC) installation remains blocked pending chilled-water piping, "
            "and the mechanical contractor was tasked to recover the piping sequence.<br/>"
            "13.4  The team agreed to reflect these positions in the next weekly programme update and to "
            "track the four flagged high-risk activities until each is closed.", SS["Body"]),

        Paragraph("14.  Consolidated Decision Log", SS["H2"]),
        Paragraph(
            "For the record, the meeting confirmed the following decisions and their owners. These are in "
            "addition to the action items of Section 6 and are tracked in the project decision register.", SS["Body"]),
        spec_table([
            ["DEC-1", "Hold UPS PO until 800/1000 kVA deviation dispositioned", "P. Kulkarni"],
            ["DEC-2", "Issue Cummins generator approval this week after cert review", "M. Rao"],
            ["DEC-3", "Require Eaton to reissue compliance statement (4 deviations)", "A. Deshpande"],
            ["DEC-4", "Track LV switchboard 3-week slip; request recovery plan", "P. Kulkarni"],
            ["DEC-5", "Accelerate chilled-water piping to unblock CRAC install", "M. Rao"],
            ["DEC-6", "Close RFI-031 (UPS clearance) before layout freeze", "M. Rao"],
        ], [16 * mm, 118 * mm, 40 * mm], header=("Ref", "Decision", "Owner")),
        Paragraph(
            "14.1  The chair confirmed that decisions DEC-1 and DEC-2 are the gating items for release of "
            "the UPS and generator purchase orders respectively, and that both will be reported on at the "
            "next review. Decisions DEC-4 and DEC-5 address the two active schedule blockages on the "
            "critical path.<br/>"
            "14.2  No changes to the project scope or budget were agreed at this meeting; the UPS frame "
            "decision may carry a cost and programme impact and will be brought back with options once "
            "the consultant has dispositioned the capacity deviation.", SS["Body"]),

        Paragraph("15.  Health, Safety and Quality", SS["H2"]),
        Paragraph(
            "15.1  There were no reportable health, safety or environmental incidents in the period since "
            "the previous review. Permit-to-work and safe-isolation procedures for forthcoming electrical "
            "energisation activities were reconfirmed with the contractors.<br/>"
            "15.2  Quality: the consultant reminded vendors that all submittals must be accompanied by "
            "the relevant type-test and compliance certificates, and that any parameter left blank or "
            "marked 'to be confirmed' will be treated as non-compliant until evidenced. This applies in "
            "particular to the outstanding Eaton ingress-protection statement.<br/>"
            "15.3  Documentation control: the consultant confirmed that all approved submittals, RFI "
            "responses and revised drawings will be issued through the project document-control system, "
            "and that superseded revisions are to be withdrawn from site to prevent use of out-of-date "
            "information.", SS["Body"]),

        Paragraph("16.  Distribution", SS["H2"]),
        Paragraph(
            "These minutes are circulated to all attendees and to the project directors of the client, "
            "the consultant and the principal contractors. Attachments referenced: the Q1 construction "
            "schedule (PROJECT-SCHEDULE-Q1), the current RFI log including RFI-031, and the two vendor "
            "submittals discussed. Corrections to be advised within three working days, failing which "
            "the minutes stand as a true record.", SS["Body"]),

        Paragraph("17.  Next Meeting", SS["H2"]),
        Paragraph("Procurement Review No. 4 — 29 January 2024, 10:30 IST, Site Project Office.",
                  SS["Body"]),
        Spacer(1, 6),
        Paragraph("Minutes prepared by M. Rao (Jacobs Engineering). Circulated to all attendees. "
                  "Corrections to be advised within 3 working days.", SS["Small"]),
    ]
    build_pdf(fp, flow)
    return fp


def _action_items_table():
    header = ("#", "Action", "Owner", "Due Date")
    rows = [
        ["AI-1", "Eaton to reissue compliance statement resolving 800 vs 1000 kVA frame, IP rating and efficiency.",
         "A. Deshpande (Eaton)", "22 Jan 2024"],
        ["AI-2", "Procurement to hold UPS PO until frame deviation is dispositioned by consultant.",
         "P. Kulkarni (Client)", "19 Jan 2024"],
        ["AI-3", "MEP to close RFI-031 — confirm UPS maintenance clearance and update room layout.",
         "M. Rao (Jacobs)", "26 Jan 2024"],
        ["AI-4", "Consultant to complete review of Cummins type-test certificates and issue approval.",
         "M. Rao (Jacobs)", "23 Jan 2024"],
        ["AI-5", "Expedite main LV switchboard delivery; report recovery plan for 3-week slip.",
         "P. Kulkarni (Client)", "24 Jan 2024"],
        ["AI-6", "Mechanical to accelerate chilled water piping to unblock CRAC installation.",
         "M. Rao (Jacobs)", "31 Jan 2024"],
    ]
    data = [[Paragraph(f"<b>{h}</b>", SS["CellB"]) for h in header]]
    for r in rows:
        data.append([
            Paragraph(r[0], SS["Cell"]),
            Paragraph(r[1], SS["Cell"]),
            Paragraph(r[2], SS["Cell"]),
            Paragraph(r[3], SS["Cell"]),
        ])
    t = Table(data, colWidths=[13 * mm, 96 * mm, 37 * mm, 28 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C7D2DE")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    generators = [
        ("UPS spec", gen_ups_spec),
        ("Generator spec", gen_generator_spec),
        ("UPS submittal (Eaton — deviations)", gen_ups_submittal),
        ("Generator submittal (Cummins — PASS)", gen_generator_submittal),
        ("Project schedule XLSX", gen_schedule),
        ("RFI log XLSX", gen_rfi_log),
        ("Meeting minutes PDF", gen_minutes),
    ]
    print(f"Generating synthetic data for '{PROJECT}' ...\n")
    for label, fn in generators:
        fp = fn()
        size = os.path.getsize(fp)
        rel = os.path.relpath(fp, ROOT)
        print(f"  [OK] {label:38s} -> {rel}  ({size:,} bytes)")
    print("\nAll 7 documents generated successfully.")


if __name__ == "__main__":
    main()
