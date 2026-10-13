<!-- ZAMOR-LEGAL-TEMPLATE: replace before launch -->

# Privacy notice

> **Template.** This file is a structure for the owner and counsel to fill in. It is not legal
> advice and not a finished notice. Every paragraph in *italics* below is guidance for the person
> writing the notice; replace it with the final text. Delete the marker line at the top of this
> file only when the whole notice is final: production refuses to start while it is present.
> The facts listed under each heading describe what the software does today
> (docs/DATA_MODEL.md, docs/INTEGRATIONS.md); check them against the deployed version.

Last updated: *date*

## Who we are

*Name and contact details of the controller (the company or person running Zamor), and of the
data protection officer or representative if one is required. Say which country's law applies.*

## What Zamor is (and is not)

*One short paragraph: Zamor turns training notes into structured sessions and estimated load
figures. The estimates are not medical advice and do not diagnose or predict injuries.*

## Data we collect

*List each kind of data, why it is collected, and the legal basis for each use. Facts to cover:*

- *Account: email address, password (stored only as a one-way hash), display name, date of
  birth (used to apply the rules for people under 18), timezone, units, handedness, and when the
  email address was confirmed and the terms and this notice were accepted (with their versions).*
- *Training you log: the text you type, the sessions, activities and corrections made from it,
  matches, tournaments, equipment, wellness check-ins, soreness and pain entries, and the load
  estimates Zamor calculates from them.*
- *Wearable imports: Apple Health files you upload. The file is deleted as soon as it has been
  read; if reading is interrupted (for example a server restart) it is removed by the daily
  cleanup once it is more than an hour old, so at most about a day later. Only workouts and
  resting heart rate, heart-rate variability and sleep duration from the last 180 days are kept.
  A record of each import (its status, error code and counts only, no file name and no content)
  is kept for 30 days.*
- *Connected apps (WHOOP, Garmin), only if you connect them: workouts (type, times, heart rate,
  distance), resting heart rate, heart-rate variability and sleep duration from the last 30 days
  and then ongoing. Access tokens are stored encrypted. Explain what the provider sends that Zamor
  discards (for example recovery and strain scores, calories, stress, Body Battery).*
- *Sharing records: who you share with, what, until when, guardian links, and a log of each
  time a person you share with viewed your data (kept as long as your account exists).*
- *Sharing invitations: when you invite someone by email, Zamor does not store the address. It
  keeps a keyed hash of it (to recognise the person when they sign up and confirm that address)
  and a masked form for your own list (first letter and domain, for example `b***@example.com`).
  An invitation that was never accepted is deleted 30 days after it ended (withdrawn, declined
  or past its end date). Only an address that already belongs to a confirmed adult account
  receives an invitation email.*
- *Pending email change: when you ask to change your email address, the new address is stored
  with the single-use confirmation link record until the change is confirmed or the record is
  deleted, at most about 48 hours.*
- *Waitlist (before launch): an email address, an "I'm 13 or older" confirmation and where the
  sign-up came from (for example a campaign tag). Deleted after 180 days, or with the account of
  the same email.*
- *Dictation: if you use the microphone button to dictate a session, your browser's speech
  recognition service turns speech into text (on some browsers this sends audio to the browser
  maker, for example Google or Apple). Zamor receives only the resulting text.*
- *Security records: rate-limit counters (keyed hashes of an email address or IP address, never
  the address itself, kept up to about two days), and single-use email link records (stored as
  hashes, expire within 24 hours).*

## Ask Zamor and other processing by service providers

*Name each processor and what it receives. Facts to cover: when you parse a session, the text you
typed is sent to the AI model provider to turn it into a structured session. The weekly summary
sends structured summaries of your logged training and the averages of your wellness check-ins
(sleep quality, fatigue, stress and soreness: health data) to the same provider. Ask Zamor (only if you
turn it on) sends the text of your question and structured summaries of your training, wellness
and recovery data. Say who the provider is, where it processes data, whether it may retain or train on
it under your contract, and the transfer safeguards. Also list hosting, email delivery and backup
storage providers.*

## How long we keep data

*Facts to cover: your entries are kept until you delete them or your account. The text of a
session draft that was never saved is erased after 30 days. Database backups are kept for 14 days,
so deleted data can remain in a backup for up to 14 days. When an account is deleted, its random
id is kept for 35 days in a deletion ledger so that a restored backup cannot bring it back; the
ledger holds no other information.*

## Sharing your data

*Explain that nothing is shared unless you choose to, with whom you can share (coach, strength and
conditioning coach, physio, family, guardian), that you can stop sharing at any time, and that
coaches can never require it.*

## People under 18

*Explain the minimum age (13), what is different for 13 to 17 year olds (sharing with coaches
needs a guardian's approval; guardian links), how a parent or guardian can contact you, and any
local rules on the age of digital consent. Write this section in plain language a 13 year old can
follow.*

## Your rights

*List the rights that apply (access, correction, deletion, portability, objection, withdrawal of
consent, complaint to a supervisory authority) and how to use them. Facts to cover: you can export
all your data (JSON, CSV or PDF) and delete your account from Settings at any time; deletion is
immediate.*

## Security

*Summarise the safeguards in plain terms (encryption in transit, hashed passwords, encrypted
provider tokens, access controls, encrypted off-site backups).*

## Changes to this notice

*How you will tell people about changes. Note that a new version is shown at signup and its
version is recorded with the account.*

## Contact

*An email address (and postal address if required) for privacy questions and requests.*
