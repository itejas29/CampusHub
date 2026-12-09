# College rollout and acceptance

Status: engineering preparation. No college acceptance, privacy approval or service-level agreement has been signed. Testing passwords are intentionally unchanged at the owner's request; individual credentials remain a release prerequisite.

## Owners and escalation

Technical owner: Tejas Singh (`@itejas29`), responsible for deployment, incident coordination, backups and restore evidence. Backup engineer: assign the teammate before handover. The college must nominate a departmental administrator and an IT/privacy contact. Keep their private contact details in the deployment's operational configuration, not this public repository.

For an outage, the technical owner acknowledges the alert, checks the availability probe and deployment logs, and determines whether rollback is safe. Escalate to the backup engineer if the owner is unavailable, and to college IT for institutional access or data issues. Agree staffed support hours, acknowledgement targets and an escalation deadline before selling support; none are promised by this document.

## Acceptance session

Run this on isolated staging with synthetic records, then repeat approved checks with nominated college representatives. Record the build SHA, environment, date, tester and evidence for each row. The college representative signs only after observing the result.

| Tester | Check | Expected result | Result / evidence / signature |
|---|---|---|---|
| Student, semester 6 | Open Summer internship and register in an open window | Eligible programme is visible and registration succeeds once | Pending |
| Student, semester 7 | Open internship list and attempt direct Summer registration | New Summer registration is unavailable; existing historical records remain readable within scope | Pending |
| Coordinator | Assign a mentor and change the assignment | Correct department scope; only one active assignment; audit trail present | Pending |
| Student | Upload a clean document and a harmless scanner test file | Clean upload succeeds; rejected or unscanned content cannot be downloaded | Pending |
| Mentor | Review assigned student's document, request correction, approve and evaluate | Assignment scope enforced; correction/approval saved; internship scores retained | Pending |
| HoD | Browse department students and individual profiles | All authorised department records visible; another department's records denied | Pending |
| Unrelated faculty/student | Request another student's private profile and file by ID | Access denied without leaking personal data | Pending |
| College administrator | Check academic year, semester progression, dates, coordinator ownership and reporting rules | Matches written college policy | Pending |
| Student and HoD | Inspect menus and reports | Electives and academic grades/CPI hidden; internship evaluations available | Pending |
| IT/owner | Restore isolated backup, verify records/files, simulate alert and rollback | Recorded recovery evidence; confirmed alert receipt; no live-data writes | Pending |

Acceptance requires zero unresolved critical/high security defects and written disposition of other issues. A software test report cannot substitute for these signatures.

## Data and privacy agreement

Before ingesting or using college records commercially, obtain written approval covering:

- College ownership of records and its authority to provide the roster, faculty portfolios and uploaded documents.
- Approved fields, permitted users, departmental visibility, purposes and handling of student/guardian information.
- Hosting region, subprocessors, authorised operators, incident notification contact and contractually agreed notification times.
- Export, correction, account deactivation, retention, deletion and legal-hold procedures. Do not delete academic records or backups based on an assumed retention period.
- College-approved retention periods for accounts, documents, security logs and backups. A seven-day engineering backup target is not an approved academic retention policy or a recovery guarantee.
- Offboarding: export in agreed formats, verify receipt, revoke operator access and perform approved deletion with a record of completion.

The owner must arrange an independent security assessment with agreed scope, rules of engagement and remediation evidence before a paid production rollout. An automated code review is supplementary evidence, not that assessment.

## Branding, training and handover

Obtain approved college name, logo, domain and permission to use each. Keep an accessible support contact visible in the institution's deployment. Train one departmental administrator, coordinators and mentors using synthetic records; provide students with the registration/document process and recovery/support instructions. Record attendance and supply a short runbook.

Handover includes college-owned cloud/billing access, repository access with least privilege, backup/restore evidence, deployment and rollback instructions, the signed acceptance sheet, contact list, dependency-update ownership and a schedule for reviewing permissions. Agree price, licensing, support scope, maintenance windows and exit terms separately.

## Release gates

Required before paid production: complete the acceptance sheet, name the backup/support contacts, approve the data agreement and retention policy, verify cloud recovery and alerts, approve load capacity for the intended cohort, complete independent security review, and replace testing credentials. Preserve the current testing credentials until that final production transition is authorised.
