# PRIVACY AND CONSENT

This is a project policy, not legal advice. Confirm the details with your
college or organisation before collecting data from other people.

## 1. Principles
- Consent first: no one is enrolled or recorded without written consent.
- Purpose limitation: data is used only for this project's recognition and evaluation.
- Minimisation: store embeddings, not photos, wherever possible.
- Local only: no upload to any cloud or third-party service.
- Deletion: anyone can withdraw and have their data removed.
- Honesty: participants are told what the system can and cannot do.

## 2. Data inventory
| Data | Why | Stored where | Kept until |
|---|---|---|---|
| Name and role | label for attendance | local DB (`person`) | until withdrawal or project end |
| Face embeddings | recognition | local DB (`embedding`) | same |
| Consent timestamp | proof of consent | local DB (`person`) | same |
| Evaluation images and clips | measure accuracy and spoof tests | `data/eval/` (gitignored) | deleted after the final report, unless the person agrees to keep them |
| Event log (time, decision, score) | attendance and audit | local DB (`event`) | until project end |
| Snapshots (optional) | audit | `data/evidence/` | off by default; `evidence.retention_days` |
| Denied/unknown snapshots (optional) | audit | `data/evidence/` | separate switch, off by default; same retention |

## 3. Security measures
- Database and `data/` stored in an encrypted folder or encrypted at rest.
- `data/`, `models/`, `*.db` and result images are gitignored; never commit them.
- Evaluation ids are anonymised (P01, P02); the name table is kept separately.
- Access to the machine is protected by an account password and disk encryption.
- Delete-person removes embeddings, linked snapshots and evaluation images.

## 4. Spoof testing rules
Attack material (printed photos, replay videos) is made only from images of
people who consented to being used for spoof tests. Destroy it after testing.

## 5. Legal note (India)
India's Digital Personal Data Protection Act treats facial data as personal
data. In general it expects informed consent, collecting only what is needed,
and deleting data once the purpose is done, and its rules apply in phases.
Always offer a non-biometric alternative (for example manual attendance) to
anyone who declines. Check the current details and your institution's policy.

## 6. If something goes wrong
If data is lost, shared by mistake or accessed by someone unauthorised:
stop using the system, note what happened and when, tell the affected
volunteers, and delete or secure the data.

## 7. Consent form (template)

**Project:** Face Recognition Attendance and Entry System (academic project)
**Researcher:** [your name], [contact]

**What the project does.** It recognizes faces to mark attendance and
control a simulated entry point, and I will test how accurate it is.

**What I will collect.** Images or short video of your face, converted to
numerical face signatures (embeddings), your name, and records of when the
system recognized you. For spoof testing, I may use a photo or video of you
only if you tick that box below.

**How it is stored.** Locally on my encrypted computer. It is not uploaded
anywhere and not shared outside the project.

**How long.** Until [date / end of project]. Evaluation images are deleted
after the final report unless you agree otherwise.

**Your choices.** Taking part is voluntary. You can decline, and a manual
alternative will be offered. You can withdraw at any time and ask for your
data to be deleted by contacting [contact].

**Known limits.** The system can make mistakes and is not a certified
security product.

- [ ] I understand and agree to my face data being used as described.
- [ ] I agree to my photo or video being used to test spoof detection.
- [ ] I agree to my evaluation images being kept after the report ([until ____]).

Name: ______________________  Signature: ______________________  Date: __________

## 8. Withdrawal form (template)
I, ______________________, withdraw my consent for the Face Recognition
Attendance and Entry System project and ask for my data to be deleted.
Signature: ______________________  Date: __________
Deletion completed on: __________  by: __________
