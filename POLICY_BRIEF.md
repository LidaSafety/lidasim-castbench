# Cast — a plain-language brief for policymakers

*A one-page guide. No technical background needed.*

## The problem

Lots of proposed AI rules sound tough but fail once they meet the real world.
A rule usually fails for one of a few simple reasons:

- It targets the wrong company, and the one that matters is somewhere else.
- No one can actually check whether the rule is being followed.
- No one has the power to impose consequences when it is broken.
- The rule reacts too slowly, so the technology moves faster than the rule.
- The technology has already spread and cannot be pulled back.

Today there is no easy way to see, before you pass a rule, which of these
traps it falls into.

## What Cast does

Cast is a **checklist that stress-tests a proposed AI rule before it is
adopted.** You describe the rule; Cast returns a short, briefing-style
diagnosis, for example:

> "This rule is promising, but it fails unless you also cover offshore
> compute providers, let an independent body verify compliance, give a
> regulator the power to pause deployment, and act before the model is
> released."

Cast does **not** tell you which policy to pass. It shows you **where a policy
would break and which missing piece to add** — so you can fix it before, not
after, harm occurs.

## The six questions Cast asks about any AI rule

1. **Who must the rule reach?** Does it cover the company that actually
   matters, or can the activity move to someone it doesn't cover?
2. **Can anyone check compliance?** Is there an independent way to verify the
   rule is followed, or is it just self-reported?
3. **Can anyone impose consequences?** If the rule is broken, does someone have
   the authority to pause, revoke, fine, or require a fix?
4. **Is the response fast enough?** Does the rule keep up as AI capabilities
   change, or does it go stale?
5. **Can the technology still be controlled?** If it assumes access can be
   revoked, is that still true once a model is copied and shared?
6. **What fix actually works?** Which single change would most reduce the risk
   — not just a generically "tougher" rule?

## A worked example

**Proposed rule:** "Large AI training runs must be reported by domestic cloud
providers."

**Cast's diagnosis:** This improves visibility at home, but the rule misses the
actor that matters if training simply moves to an offshore provider. It **fails
on coverage.**

**Suggested fix:** International reporting, cloud-provider "know-your-customer"
rules, or chip-supply monitoring — not just tougher domestic penalties.

## Who it is for, and who does the work

Cast is built for **policy staff, regulators, AI safety institutes, think
tanks, and expert advisory groups** — the people who prepare advice for elected
officials. Experts and staff run the checklist; Cast organizes their judgment
into a comparable, defensible diagnosis. It is a decision-support tool, **not an
automated system that replaces human judgment.**

## What it is not

- Not a prediction of catastrophe.
- Not a recommendation of which policy to adopt.
- Not an automated oracle — a human stays in the loop.

## Status

Cast is an early **pilot**. It reliably identifies the *type* of failure a rule
is exposed to; pinning down the single most important fix is harder and is the
part still being validated with human experts. The full method, data, and
evidence are in the accompanying technical paper.
