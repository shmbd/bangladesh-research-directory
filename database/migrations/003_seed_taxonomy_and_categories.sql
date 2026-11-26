-- ==============================================================================
-- Bangladesh Research Directory (BRD)
-- Migration 003: Standardized Researcher Categories (22), Hierarchical Scientific
-- Discipline Taxonomy (28+ top & sub-disciplines), and Governance System Configs
-- ==============================================================================

BEGIN;

-- 1. Standardized Researcher Categories (Section 5 — All 22 Categories)
INSERT INTO researcher_categories (slug, name, group_name, rank_order, is_faculty, is_scientific_cadre, is_early_career_or_trainee, aliases, description)
VALUES
    ('professor-emeritus', 'Professor and Emeritus Professor', 'University Faculty', 10, TRUE, FALSE, FALSE, ARRAY['Professor', 'Emeritus Professor', 'Distinguished Professor', 'Supernumerary Professor', 'Selection Grade Professor'], 'Senior tenured university professors, distinguished professors, and emeritus professors.'),
    ('associate-professor', 'Associate Professor', 'University Faculty', 20, TRUE, FALSE, FALSE, ARRAY['Assoc. Prof.', 'Assoc Professor'], 'Mid-to-senior academic faculty rank at universities and medical institutions.'),
    ('assistant-professor', 'Assistant Professor', 'University Faculty', 30, TRUE, FALSE, FALSE, ARRAY['Asst. Prof.', 'Asst Professor'], 'Academic faculty rank involved in teaching and independent or collaborative research.'),
    ('lecturer', 'Lecturer', 'University Faculty', 40, TRUE, FALSE, FALSE, ARRAY['Senior Lecturer', 'Adjunct Lecturer'], 'Academic faculty lecturer engaged in university teaching and scholarly research.'),
    ('chief-scientific-officer', 'Chief Scientific Officer', 'Scientific Cadre', 50, FALSE, TRUE, FALSE, ARRAY['CSO', 'Director (Research)'], 'Highest scientific research rank in national research institutes (e.g., BCSIR, BARI, BRRI, BAEC).'),
    ('principal-scientific-officer', 'Principal Scientific Officer', 'Scientific Cadre', 60, FALSE, TRUE, FALSE, ARRAY['PSO'], 'Senior research leadership rank in government and autonomous scientific institutes.'),
    ('senior-scientific-officer', 'Senior Scientific Officer', 'Scientific Cadre', 70, FALSE, TRUE, FALSE, ARRAY['SSO'], 'Experienced scientific investigator rank in national research institutes.'),
    ('scientific-officer', 'Scientific Officer', 'Scientific Cadre', 80, FALSE, TRUE, FALSE, ARRAY['SO', 'Medical Research Officer'], 'Core research scientist cadre across government and specialized research institutes.'),
    ('research-scientist', 'Research Scientist', 'Research Staff', 90, FALSE, TRUE, FALSE, ARRAY['Senior Scientist', 'Associate Scientist', 'Assistant Scientist', 'Staff Scientist'], 'Dedicated scientist appointment in independent, international, or specialized research organizations.'),
    ('research-fellow', 'Research Fellow', 'Research Staff', 100, FALSE, FALSE, FALSE, ARRAY['Senior Research Fellow', 'Visiting Research Fellow'], 'Fellowship-appointed researcher conducting specialized research programmes.'),
    ('research-associate', 'Research Associate', 'Research Staff', 110, FALSE, FALSE, FALSE, ARRAY['Senior Research Associate', 'Project Research Associate'], 'Postgraduate or doctoral researcher working on funded research programmes.'),
    ('research-assistant', 'Research Assistant', 'Early Career & Doctoral', 120, FALSE, FALSE, TRUE, ARRAY['Graduate Research Assistant', 'Research Investigator'], 'Research support and investigation personnel actively contributing to empirical studies.'),
    ('postdoctoral-researcher', 'Postdoctoral Researcher', 'Early Career & Doctoral', 130, FALSE, FALSE, TRUE, ARRAY['Postdoctoral Fellow', 'Postdoc', 'PDF'], 'Doctoral degree holder conducting advanced postdoctoral research.'),
    ('phd-researcher', 'PhD Researcher', 'Early Career & Doctoral', 140, FALSE, FALSE, TRUE, ARRAY['PhD Candidate', 'PhD Fellow', 'Doctoral Researcher', 'PhD Student'], 'Doctoral candidate actively conducting original dissertation research.'),
    ('mphil-researcher', 'MPhil Researcher', 'Early Career & Doctoral', 150, FALSE, FALSE, TRUE, ARRAY['MPhil Fellow', 'M.Phil. Researcher'], 'Master of Philosophy researcher conducting thesis-based research.'),
    ('masters-research-student', 'Research-based Master''s Student', 'Early Career & Doctoral', 160, FALSE, FALSE, TRUE, ARRAY['MS Thesis Student', 'MSc Research Student'], 'Master''s student enrolled in a formal thesis or laboratory research track.'),
    ('medical-academician', 'Medical Academician', 'Medical & Clinical', 170, TRUE, FALSE, FALSE, ARRAY['Professor of Medicine', 'Associate Professor (Clinical)', 'Registrar (Academic)'], 'Faculty member at a medical university or teaching hospital conducting medical research.'),
    ('clinical-researcher', 'Clinical Researcher', 'Medical & Clinical', 180, FALSE, TRUE, FALSE, ARRAY['Clinical Scientist', 'Clinical Trial Investigator', 'Epidemiologist'], 'Clinician or health researcher conducting clinical, epidemiological, or public health studies.'),
    ('research-engineer', 'Research Engineer', 'Technical & Laboratory', 190, FALSE, TRUE, FALSE, ARRAY['Principal Engineer (Research)', 'Senior Research Engineer', 'R&D Engineer'], 'Engineering professional developing experimental hardware, software, or industrial R&D.'),
    ('laboratory-scientist', 'Laboratory Scientist', 'Technical & Laboratory', 200, FALSE, TRUE, FALSE, ARRAY['Senior Laboratory Scientist', 'Reference Laboratory Scientist', 'Microbiologist (Lab)'], 'Specialist scientist managing analytical, diagnostic, or experimental research laboratories.'),
    ('independent-researcher', 'Independent Researcher', 'Independent & Other', 210, FALSE, FALSE, FALSE, ARRAY['Independent Scholar', 'Research Consultant'], 'Independent scholar publishing peer-reviewed research without formal institutional employment.'),
    ('other-research-personnel', 'Other Academic and Research Personnel', 'Independent & Other', 220, FALSE, FALSE, FALSE, ARRAY['Visiting Scholar', 'Research Coordinator', 'Biostatistician'], 'Other identifiable personnel actively contributing to scholarly research.')
ON CONFLICT (slug) DO UPDATE SET
    name = EXCLUDED.name,
    group_name = EXCLUDED.group_name,
    rank_order = EXCLUDED.rank_order,
    aliases = EXCLUDED.aliases,
    description = EXCLUDED.description;

-- 2. Hierarchical Scientific Discipline Taxonomy (Section 6)
-- Insert Top-Level Parent Disciplines first
INSERT INTO disciplines (slug, name, level, sort_order, description, keywords, alternative_names)
VALUES
    ('biological-sciences', 'Biological Sciences', 1, 10, 'Fundamental and applied study of living organisms, cellular processes, ecology, and biodiversity.', ARRAY['biology', 'zoology', 'botany', 'biochemistry', 'cell biology', 'biodiversity'], ARRAY['Life Sciences', 'Biosciences']),
    ('medical-sciences', 'Medical Sciences', 1, 20, 'Clinical medicine, public health, disease mechanisms, diagnostics, and health systems research.', ARRAY['medicine', 'public health', 'clinical medicine', 'maternal health', 'non-communicable diseases', 'global health'], ARRAY['Health Sciences', 'Medicine & Public Health']),
    ('pharmaceutical-sciences', 'Pharmaceutical Sciences', 1, 30, 'Drug discovery, pharmacology, pharmaceutics, medicinal chemistry, and natural products.', ARRAY['pharmacy', 'pharmacology', 'drug delivery', 'medicinal chemistry', 'pharmacognosy', 'natural products'], ARRAY['Pharmacy', 'Pharmacology']),
    ('agricultural-sciences', 'Agricultural Sciences', 1, 40, 'Crop science, agronomy, soil science, plant breeding, plant pathology, and sustainable agriculture.', ARRAY['agronomy', 'rice breeding', 'soil science', 'horticulture', 'plant pathology', 'entomology', 'jute', 'climate-smart agriculture'], ARRAY['Agriculture', 'Agronomy & Crop Science']),
    ('veterinary-sciences', 'Veterinary Sciences', 1, 50, 'Animal health, livestock production, zoonotic diseases, veterinary pathology, and poultry science.', ARRAY['veterinary medicine', 'livestock', 'poultry', 'zoonoses', 'animal nutrition', 'theriogenology'], ARRAY['Veterinary Medicine & Animal Science']),
    ('food-science-and-technology', 'Food Science and Technology', 1, 60, 'Food safety, human nutrition, food processing, post-harvest technology, and functional foods.', ARRAY['food safety', 'human nutrition', 'food engineering', 'probiotics', 'mycotoxins', 'post-harvest'], ARRAY['Food Engineering', 'Nutrition & Food Science']),
    ('environmental-sciences', 'Environmental Sciences', 1, 70, 'Climate change adaptation, water resources, pollution monitoring, disaster resilience, and forestry.', ARRAY['climate change', 'arsenic contamination', 'water quality', 'air pollution', 'forestry', 'sundarbans', 'wetlands', 'disaster management'], ARRAY['Environment & Climate Science']),
    ('marine-sciences', 'Marine Sciences', 1, 80, 'Oceanography, coastal ecosystems, Bay of Bengal dynamics, marine biotechnology, and blue economy.', ARRAY['oceanography', 'bay of bengal', 'marine biotechnology', 'coastal zone', 'coral', 'mangrove', 'blue economy'], ARRAY['Oceanography & Coastal Sciences']),
    ('fisheries-and-aquaculture', 'Fisheries and Aquaculture', 1, 90, 'Inland and marine capture fisheries, sustainable aquaculture, fish genetics, and aquatic health.', ARRAY['aquaculture', 'hilsa', 'shrimp', 'fish genetics', 'aquatic animal health', 'limnology'], ARRAY['Fisheries Science']),
    ('chemistry', 'Chemistry', 1, 100, 'Organic, inorganic, physical, analytical, polymer, and materials chemistry.', ARRAY['organic chemistry', 'inorganic chemistry', 'analytical chemistry', 'catalysis', 'nanomaterials', 'electrochemistry'], ARRAY['Chemical Sciences']),
    ('physics', 'Physics', 1, 110, 'Condensed matter, nuclear physics, medical physics, photonics, plasma, and theoretical physics.', ARRAY['condensed matter', 'nuclear physics', 'reactor physics', 'solar cells', 'photonics', 'medical physics'], ARRAY['Physical Sciences']),
    ('mathematics', 'Mathematics', 1, 120, 'Pure mathematics, applied mathematics, statistics, data science foundations, and mathematical modelling.', ARRAY['applied mathematics', 'fluid dynamics', 'numerical analysis', 'statistics', 'biostatistics', 'operations research'], ARRAY['Mathematics & Statistics']),
    ('engineering', 'Engineering', 1, 130, 'Civil, electrical, mechanical, chemical, textile, industrial, biomedical, and water resources engineering.', ARRAY['civil engineering', 'electrical engineering', 'power systems', 'mechanical engineering', 'textile engineering', 'water resources', 'renewable energy', 'semiconductors'], ARRAY['Engineering & Technology']),
    ('computer-science-and-ai', 'Computer Science and Artificial Intelligence', 1, 140, 'Machine learning, NLP, Bangla computing, cybersecurity, software engineering, and distributed systems.', ARRAY['artificial intelligence', 'machine learning', 'deep learning', 'bangla nlp', 'computer vision', 'cybersecurity', 'iot', 'hci'], ARRAY['Computer Science', 'CSE & AI']),
    ('social-sciences', 'Social Sciences', 1, 150, 'Sociology, political science, public administration, anthropology, demography, and development studies.', ARRAY['development studies', 'sociology', 'anthropology', 'governance', 'migration', 'gender studies', 'public policy'], ARRAY['Social & Policy Sciences']),
    ('economics', 'Economics', 1, 160, 'Development economics, macroeconomics, agricultural economics, poverty analysis, and trade policy.', ARRAY['development economics', 'microfinance', 'poverty', 'labour economics', 'rmg sector', 'econometrics', 'trade'], ARRAY['Economic Sciences']),
    ('humanities', 'Humanities', 1, 170, 'History, Bengali and world literature, linguistics, philosophy, archaeology, and cultural heritage.', ARRAY['bengali literature', 'linguistics', 'south asian history', 'archaeology', 'philosophy', 'cultural studies'], ARRAY['Arts & Humanities']),
    ('education', 'Education', 1, 180, 'Curriculum design, educational policy, STEM pedagogy, higher education governance, and inclusive education.', ARRAY['pedagogy', 'curriculum', 'educational assessment', 'higher education', 'teacher training', 'edtech'], ARRAY['Educational Research']),
    ('other-academic-disciplines', 'Other Academic Disciplines', 1, 190, 'Law, business administration, architecture, urban planning, library & information science, and interdisciplinary studies.', ARRAY['law', 'urban planning', 'architecture', 'business administration', 'information science'], ARRAY['Interdisciplinary & Professional Studies'])
ON CONFLICT (slug) DO NOTHING;

-- Insert Specialized Subdisciplines (Level 2) linked to Parent Disciplines
INSERT INTO disciplines (slug, name, parent_id, level, sort_order, description, keywords, alternative_names)
SELECT sub.slug, sub.name, p.id, 2, sub.sort_order, sub.description, sub.keywords, sub.alt_names
FROM (
    VALUES
        ('microbiology', 'Microbiology', 'biological-sciences', 11, 'Bacteriology, mycology, microbial ecology, antimicrobial resistance, and probiotics.', ARRAY['microbiology', 'probiotics', 'antimicrobial resistance', 'amr', 'bacteriology', 'gut microbiome', 'microbial natural products'], ARRAY['Industrial & Environmental Microbiology']),
        ('molecular-biology', 'Molecular Biology', 'biological-sciences', 12, 'Gene expression, protein interactions, cellular signalling, and molecular diagnostics.', ARRAY['molecular biology', 'pcr', 'crispr', 'gene expression', 'proteomics', 'cell signalling'], ARRAY['Cellular & Molecular Biology']),
        ('biotechnology', 'Biotechnology', 'biological-sciences', 13, 'Genetic engineering, industrial bioprocessing, plant biotechnology, and marine/microbial biotechnology.', ARRAY['biotechnology', 'genetic engineering', 'marine biotechnology', 'plant tissue culture', 'bioprocess', 'enzymes'], ARRAY['Genetic Engineering & Biotechnology']),
        ('genetics-and-genomics', 'Genetics and Genomics', 'biological-sciences', 14, 'Whole-genome sequencing, population genetics, agricultural genomics, and pathogen genomics.', ARRAY['genomics', 'genetics', 'agricultural genomics', 'metagenomics', 'sequencing', 'jute genome', 'transcriptomics'], ARRAY['Genomics']),
        ('bioinformatics', 'Bioinformatics', 'biological-sciences', 15, 'Computational biology, sequence analysis, structural bioinformatics, and systems biology.', ARRAY['bioinformatics', 'computational biology', 'molecular docking', 'phylogenetics', 'systems biology', 'multi-omics'], ARRAY['Computational Biology']),
        ('biomedical-sciences', 'Biomedical Sciences', 'medical-sciences', 21, 'Pathobiology, translational medicine, clinical biochemistry, and regenerative medicine.', ARRAY['biomedical', 'translational medicine', 'biomarkers', 'oncology', 'molecular pathology'], ARRAY['Translational Biomedical Research']),
        ('immunology', 'Immunology', 'medical-sciences', 22, 'Host immune response, vaccine development, mucosal immunity, and immunodiagnostics.', ARRAY['immunology', 'vaccines', 'cholera vaccine', 'mucosal immunity', 'antibodies', 'cytokines'], ARRAY['Vaccine & Immune Sciences']),
        ('virology', 'Virology', 'medical-sciences', 23, 'Emerging viral pathogens, dengue, nipah, influenza, enteric viruses, and viral genomics.', ARRAY['virology', 'dengue', 'nipah virus', 'arbovirus', 'rotavirus', 'sars-cov-2', 'viral surveillance'], ARRAY['Medical Virology']),
        ('epidemiology', 'Epidemiology', 'medical-sciences', 24, 'Infectious and chronic disease surveillance, outbreak investigation, demographic surveillance, and biostatistics.', ARRAY['epidemiology', 'disease surveillance', 'outbreak', 'cohort study', 'maternal child health', 'icddrb', 'iedcr'], ARRAY['Public Health & Epidemiology']),
        ('agricultural-genomics', 'Agricultural Genomics and Breeding', 'agricultural-sciences', 41, 'Marker-assisted selection, stress-tolerant rice/wheat/jute varieties, and crop functional genomics.', ARRAY['agricultural genomics', 'salinity tolerance', 'submergence tolerance', 'marker-assisted selection', 'crop breeding'], ARRAY['Crop Genomics']),
        ('marine-biotechnology', 'Marine Biotechnology', 'marine-sciences', 81, 'Bioactive marine natural products, seaweed cultivation, and marine microbial bioprospecting.', ARRAY['marine biotechnology', 'seaweed', 'marine natural products', 'marine microbes', 'bioprospecting'], ARRAY['Blue Biotechnology'])
) AS sub(slug, name, parent_slug, sort_order, description, keywords, alt_names)
JOIN disciplines p ON p.slug = sub.parent_slug
ON CONFLICT (slug) DO NOTHING;

-- 3. Default System Configurations (Governance, Schedules & National Coverage Reference Context)
INSERT INTO system_configs (key, value, category, description)
VALUES
    (
        'governance_policy',
        '{"auto_publish_collected_records": false, "require_evidence_for_verification": true, "publication_implies_current_employment": false, "require_admin_mfa": true, "reverification_interval_months": 9, "redact_personal_phones_and_private_emails": true}'::jsonb,
        'governance',
        'Mandatory editorial and data protection policies enforced across collectors and admin workflows.'
    ),
    (
        'automation_schedule',
        '{"institutional_source_monitoring": "weekly (Mondays 02:00 UTC)", "institutional_staff_collection": "monthly (1st day 03:00 UTC)", "openalex_sync": "monthly (3rd day 04:00 UTC)", "orcid_sync": "monthly (5th day 04:00 UTC)", "crossref_sync": "monthly (7th day 04:00 UTC)", "pubmed_sync": "monthly (9th day 04:00 UTC)", "duplicate_detection": "weekly (Wednesdays 03:00 UTC)", "stale_profile_detection": "monthly (15th day 02:00 UTC)", "employment_reverification_window_months": 9}'::jsonb,
        'automation',
        'Configured automation frequencies aligned with GitHub Actions workflows.'
    ),
    (
        'national_reference_context',
        '{"ugc_listed_public_universities_approx": 55, "ugc_listed_private_universities_approx": 115, "bars_nars_research_institutes_approx": 13, "ror_indexed_bd_organizations": 364, "note": "Reference context figures from UGC/ROR/BARC public registries for coverage comparison ONLY. Never combined with or presented as actual BRD database counts."}'::jsonb,
        'analytics',
        'External reference denominators strictly separated from actual database counts.'
    )
ON CONFLICT (key) DO NOTHING;

COMMIT;
