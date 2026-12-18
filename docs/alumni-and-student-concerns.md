# Alumni profiles and confidential student concerns

Implemented on `codex/alumni-conduct-workflows`. This change is prepared locally;
it has not been pushed, merged, migrated on AWS or deployed to the live site.

## Alumni

Official `Student.status == GRADUATED` unlocks the alumni dashboard using the
existing account. Merely being in Semester VIII does not unlock it. Final-semester
promotion retains its existing graduation rules and now links its notification
to `/alumni/me`. No existing cohort is automatically graduated by this change.

- `/` becomes the graduate's alumni dashboard.
- `/alumni/me` saves graduation year, personal email, phone, LinkedIn,
  organization, role, location, skills, mentoring interests, bio and availability.
- `/alumni/consent` explains the audience and purpose, records an explicit choice,
  and offers withdrawal. Each contact channel is separately optional.
- `/alumni` is an authenticated, searchable, paginated directory of opted-in
  graduates. Career/profile text is shared when listed; alumni are reminded to
  keep private details out of their bio and other directory fields.

Sharing defaults to off. Authentication email/phone are never substituted into
the directory. Directory serialization removes unapproved contact fields for all
readers, including staff. Searches do not inspect private contact fields. Only
the profile owner can save profile or consent. Consent version, time and choices
are audited. Withdrawal hides the row from subsequent directory requests and
clears every contact permission; it cannot recall information already copied.
Inactive accounts and people no longer marked graduated are excluded. Alumni
names and degree details come from their official student record.

Additional future options worth discussing with the college: alumni-hosted talks,
opt-in job/referral opportunities and reunion events. These are not implemented.
The college should approve the consent wording and its retention/contact policy
before using it for real alumni onboarding; this UI is not a legal certification.

## Student concerns / complaints

Navigation: **Support → Student Concerns** for faculty and the HoD.

1. An active teacher searches for an active student and records a factual concern,
   category and incident date. Search exposes only name, roll, department,
   semester and mentor name, not personal contact details.
2. The student's assigned academic mentor receives an in-app notification and
   reviews the report. The mentor can select a current **Mentor–Mentee
   coordinator** appointed for the student's department.
3. That coordinator can return the concern with a clarification note or forward
   it to the department's active HoD.
4. The HoD can return for clarification, resolve, or dismiss. Each transition
   requires a note and preserves an append-only case history.

Use the existing role board to appoint a `MENTORSHIP` coordinator if needed.
An internship-only coordinator is not automatically a discipline coordinator.
There is no silent fallback that skips the mentor or coordinator. Missing or
inactive recipients produce an actionable routing error. Handler appointments
are captured on the case; a later staff departure may require restoring that
handler or a future explicit, audited reassignment tool. Automatic reassignment
and an emergency bypass are not implemented.

Only the reporter and named case handlers can read a case. A coordinator/HoD
receives access after the handoff. A reporter who is not also a handler can
follow status and their original report, but internal review notes are redacted.
Student accounts and unrelated teachers cannot read these reports. Generic
notification previews omit the student identity and allegation. Generic audit
records omit complaint text. The student-profile link is offered only when the
existing student-profile policy permits it; a complaint grants no blanket access
to documents, contacts or evaluations.

Case actions use row locking and an expected version to reject stale updates.
Reports record allegations for human review. They do not apply penalties, alter
grades, mark year-back holds, suspend students or change academic status.
Notifications currently use CampusHub's existing in-app transport, not email/SMS.

## Database and rollout

Migration: `0024_alumni_concerns`, following `0023_student_group_code`. It adds
`alumni_profiles`, `student_concerns`, and `student_concern_events`; it does not
rewrite existing student data or roles.

For deployment, run the normal reviewed backend migration/deployment process
(`alembic upgrade head`) before making the new frontend available. Do not expose
the frontend routes against an older backend. Downgrading this migration drops
the newly created feature tables and their data; preserve/export approved records
before considering a rollback after real use.

## Verification on 18 December 2026

- Full existing + new backend suite: **1,252 passed, 12 skipped** in 489.63s.
  This ran before the final small withdrawal-idempotency and return-path changes.
- Final affected suites after those changes: **21 passed** (alumni, concerns and
  promotion), including the additional idempotent withdrawal case.
- Final production frontend build, including TypeScript project checking: passed.
- Migration upgrade, model-column parity and downgrade: passed in isolated SQLite.
- Browser with six synthetic local accounts: graduate dashboard, profile save,
  LinkedIn-only consent, hidden email, withdrawal and empty directory verified.
  Withdrawal checkbox clearing was reproduced, corrected and rechecked.
- Browser complaint journey: teacher submission → mentor notification/link →
  mentor forwards → coordinator forwards → HoD closes; all four history entries
  and the HoD's authorized student-profile link verified. No console errors were
  observed in that local journey.
- API tests include anonymous/non-graduate denial, unsafe LinkedIn URLs,
  extra-field/mass-assignment denial, private-field filtering, nonparticipant case
  denial, missing mentor/HoD, wrong coordinator scope, return history, finality,
  notification recipients and stale-action rejection.

Read-only feature review found no additional confirmed authorization bypass in
the checked paths. This is not an independent penetration-test certification.
PostgreSQL-specific migration/concurrency checks remain unverified: Docker was
unavailable; the environment-dependent suite tests were skipped. A reviewed
staging run with PostgreSQL is still needed before production rollout. No real
alumni consent, complaints, student data or staff permissions were changed.
