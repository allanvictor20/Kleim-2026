# ADR-015: Email and password accounts, with the phone number kept on the account

- **Status:** Accepted
- **Date:** 2026-10-10
- **Related:** ADR-004 (phone OTP identity, superseded by this ADR), ADR-013 (brand identity); SDD §21; AUTH-01..03, PAY-03

## Context

ADR-004 made the phone number plus a one-time SMS code the only way to sign in. In use this was slow: every sign-in waits for a code, codes expire, and the three-requests-per-15-minutes limit locks people out while they are still trying. There was also no single place where a new shopper, seller or rider starts.

## Decision

- People register once with **full name, email, phone number and password**, and say whether they want to shop, sell or deliver. They accept the terms at this point (`users.terms_accepted_at`).
- They sign in with **email and password** (`POST /auth/login`). `POST /auth/register` creates the account. `POST /me/password` sets or changes the password.
- The **phone number stays on the account and is required**. Mobile-money prompts and rider calls use it automatically (`payments.service` already reads it through `identity.phones_for`), so nobody types a number at checkout. It can be changed from the profile.
- Everyone is a customer. Choosing "sell" or "deliver" adds that role as `pending`, exactly as `POST /me/roles` does, and approval is unchanged.
- The **landing page** in the customer app (`/` when signed out) is the front door for all three audiences; registration and sign-in live at `/register` and `/login`. The seller, rider and admin apps link there to create an account.
- Passwords are hashed with argon2 (`core.security.hash_password`). Sign-in gives the same answer for an unknown email and a wrong password and is limited to 10 attempts per email per 15 minutes. Emails are stored lower-case with a unique index on `lower(email)`.
- **SMS one-time-code sign-in is removed.** `POST /auth/otp/request` and `POST /auth/otp/verify`, the `otp_codes` table (migration `0014_drop_otp_codes`), the nightly prune job and the phone-login screen are gone; email and password is the only way to sign in.

The same change also adds a light/dark theme switch (saved per browser) and makes the blue-to-pink logo gradient a first-class token (`--brand-grad`), which adjusts ADR-013's "one hero moment per screen" to "hero, account header and sign-in panel".

## Consequences

- Positive: sign-in takes seconds and does not depend on SMS delivery; one obvious entry point; consent is recorded at sign-up (an M12 item).
- Negative: the phone number is **not verified** at sign-up, so a mistyped number is only discovered when a payment prompt or rider call fails. Password reset is not built (no mail service yet). Any account created by SMS code before this change that never set an email and password can no longer sign in until staff add them.
- Follow-up: verify the phone by SMS at the first mobile-money order; password reset by email; legal text behind the terms link; a shared cookie domain so the session carries between apps in production (it does on localhost because the apps share a host).

## Alternatives considered

| Option | Why not chosen |
| --- | --- |
| Keep OTP only | The inconvenience that prompted this change |
| Email + password with SMS verification at sign-up | Brings the SMS wait back into the first minute of use |
| Social sign-in (Google, Apple) | Needs provider accounts and review; can be added later beside email |
