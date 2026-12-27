"""Write two FICTIONAL policy PDFs that copy the *layout* problems of real Indian wordings.

Invented insurers, invented numbers. They exist so tests run offline.
"""
import sys
from pathlib import Path

import pymupdf

ALPHA = """A. DEFINITIONS
1. Accident means a sudden, unforeseen and involuntary event caused by external, visible and violent means.
2. Day Care Treatment means medical treatment or a surgical procedure which is undertaken under general or local
anaesthesia in a hospital or day care centre in less than 24 hours because of technological advancement.
3. Pre-Existing Disease means any condition diagnosed by a physician within 36 months before the first policy.
4. Grace Period means 30 days after the premium due date during which a payment can be made to renew the policy.
@@
B. COVERAGE
1. In-patient Hospitalisation
We will pay medical expenses if the Insured Person is admitted to a hospital for more than 24 consecutive hours.
2. Day Care Procedures
We will pay for all day care procedures. Payment is subject to the limits in Annexure I.
3. Ambulance Charges
We will pay road ambulance charges up to Rs. 2,500 per hospitalisation.
4. Pre-Hospitalisation
Medical expenses incurred up to 60 days before admission are payable.
@@
C. EXCLUSIONS
1. Pre-Existing Diseases - Code- Excl 01
Expenses related to the treatment of a pre-existing disease and its direct complications shall be excluded until
the expiry of 36 months of continuous coverage after the date of inception of the first policy.
2. Specified disease / procedure waiting period
Code- Excl 02
a. Expenses related to the treatment of the listed conditions, surgeries or treatments shall be excluded until the
expiry of 24 months of continuous coverage after the date of inception of the first policy. This exclusion shall
not be applicable for claims arising due to an accident.
b. In case of enhancement of sum insured the exclusion shall apply afresh to the extent of the increase.
c. If any of the specified diseases falls under the waiting period for pre-existing diseases, then the longer of the
two waiting periods shall apply.
d. The waiting period for listed conditions shall apply even if contracted after the policy or declared and accepted
without a specific exclusion.
e. If the Insured Person is continuously covered without any break as defined under the applicable norms on
portability, then the waiting period shall be reduced to the extent of prior coverage.
f. List of specific diseases / procedures:
1. Treatment of Cataract and diseases of the anterior and posterior chamber of the eye
2. Hernia of all types, Hydrocele, Varicocele
3. Treatment for joint replacement, unless caused by an accident
4. Stones of the urinary and biliary system
5. All types of treatment for benign prostatic hypertrophy
6. Sinusitis, deviated nasal septum, tonsillitis and adenoidectomy
7. Haemorrhoids, fissure and fistula in ano
3. 30-day waiting period - Code- Excl 03
Expenses related to the treatment of any illness within 30 days from the first policy commencement date shall be
excluded, except claims arising due to an accident, provided the same are covered.
4. Cosmetic or plastic surgery - Code- Excl 08
Expenses for cosmetic or plastic surgery are excluded unless for reconstruction following an accident, burns or cancer.
5. Hazardous or adventure sports - Code- Excl 09
Expenses for treatment necessitated by professional participation in hazardous or adventure sports are excluded.
@@
D. GENERAL CONDITIONS
1. Claim Intimation
Notice of claim must be given within 24 hours of emergency admission and 48 hours before planned admission.
2. Free Look Period
The policyholder may cancel within 30 days from receipt of the policy document.
@@
Annexure I - Limits on specified procedures
Cataract surgery: up to Rs. 40,000 per eye per policy year.
Hernia surgery: up to Rs. 75,000 per policy year.
"""

BETA = """SECTION A) PREAMBLE
This wording is issued on the basis of the proposal form and the declarations made by the Policyholder.
SECTION B) DEFINITIONS
1. Co-payment means a cost sharing requirement under which the Insured bears a specified percentage of the claim.
2. Policy Schedule means the document attached to this wording that lists the options and limits selected by you.
@@
SECTION C) COVERAGE
1. In-patient Treatment
We will pay for hospitalisation above 24 hours.
2. Modern Treatments
Robotic surgery, deep brain stimulation and stem cell therapy are payable up to 50% of the Sum Insured.
3. Maternity Package
We will pay for delivery up to the limit shown on the Policy Schedule, for a maximum of 2 deliveries, and only if the
Insured has completed the waiting period shown on the Policy Schedule.
@@
SECTION D) EXCLUSIONS
1. Pre-existing Diseases waiting period (Code-Excl01)
Treatment of a pre-existing disease is excluded until the expiry of the number of months opted by you, as specified in
the Policy Schedule.
2. Specified disease/procedure waiting period (Code-Excl02)
a) Treatment of the listed conditions is excluded until the expiry of the number of months opted by you, as specified
in the Policy Schedule, of continuous coverage after the first policy.
f) List of specific diseases/procedures:
1. Hernia
2. Cataract
3. Gall bladder stone
4. Joint replacement
3. 30-day waiting period (Code-Excl03)
Treatment of any illness within 30 days from the first policy commencement date is excluded, except accidents.
4. Obesity / Weight control (Code-Excl06)
Surgical treatment of obesity is excluded unless the body mass index is 40 or above and advised by a doctor.
@@
SECTION E) GENERAL TERMS
1. Co-payment
A co-payment of 20% applies to each claim if the Insured is aged 61 years or above when first covered.
2. Renewal
The policy is ordinarily renewable except on grounds of fraud or misrepresentation.
"""


def write(path: Path, body: str, name: str):
    doc = pymupdf.open()
    pages = body.split("@@\n")
    for n, text in enumerate(pages, 1):
        page = doc.new_page()
        page.insert_text((50, 40), f"{name} | FICTIONAL TEST DOCUMENT | {n} / {len(pages)}", fontsize=8)
        page.insert_text((50, 70), text.splitlines(), fontsize=9, lineheight=1.4)
        page.insert_text((50, 810), "Fictional insurer. Not a real policy.", fontsize=8)
    doc.save(path)


def main(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    write(out / "Alpha Demo Health.pdf", ALPHA, "Alpha Demo Health")
    write(out / "Beta Demo Care.pdf", BETA, "Beta Demo Care")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures"))
