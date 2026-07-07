The chunk counts are critically wrong. DC-SPEC-UPS-001.pdf has only 
4 chunks when it should have 40-60. The chunking is not working — 
it is likely treating the entire document as one or two chunks instead 
of splitting at 500 tokens.

Diagnose and fix the chunking in services/ingestion.py:

1. Add debug logging — print the raw extracted text length in characters 
   for each document before chunking

2. Fix the chunker — use tiktoken cl100k_base encoding to split text into 
   chunks of MAX 500 tokens with 100 token overlap. Do not split 
   mid-sentence. If the entire document text is under 500 tokens, 
   the synthetic PDFs are too short — print a warning.

3. After fixing chunking, also check if the synthetic PDF documents 
   themselves are too short. Run this and show me output:
   
   import fitz
   for pdf in ["DC-SPEC-UPS-001.pdf", "SUBMITTAL-UPS-Eaton-9395.pdf", 
               "MEETING-MINUTES-003.pdf"]:
       doc = fitz.open(f"data/specs/{pdf}") 
       text = ""
       for page in doc:
           text += page.get_text()
       print(f"{pdf}: {len(text)} characters, {len(text.split())} words")

4. If documents are under 500 words each, the synthetic data generated 
   in Phase 0 is too thin. Regenerate all PDF documents with much more 
   realistic content:
   - DC-SPEC-UPS-001.pdf: minimum 8 pages, full technical specification 
     with tables for electrical parameters, mechanical specs, environmental 
     ratings, standards compliance, installation requirements, testing 
     procedures
   - SUBMITTAL-UPS-Eaton-9395.pdf: minimum 6 pages, vendor datasheet 
     format with product overview, technical data tables, certifications, 
     dimensional drawings description, warranty terms. Include the 
     DELIBERATE deviations: 800 kVA, MTBF 150000h, no IP rating stated
   - DC-SPEC-GENERATOR-001.pdf: minimum 6 pages
   - SUBMITTAL-GEN-Cummins-C2000.pdf: minimum 5 pages, all PASS
   - MEETING-MINUTES-003.pdf: minimum 3 pages

5. After regenerating, delete all existing chunks from the database, 
   re-run seed_demo.py, and confirm chunk counts are now:
   - DC-SPEC-UPS-001.pdf: minimum 30 chunks
   - Each submittal: minimum 15 chunks
   - Meeting minutes: minimum 10 chunks

6. Re-run scripts/test_ingestion.py and show me the full output including 
   similarity scores for all 4 test queries.