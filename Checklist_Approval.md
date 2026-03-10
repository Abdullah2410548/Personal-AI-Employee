# Checklist_Approval

**Purpose:** Process approval workflow files in `/Needs_Action` folder (requests requiring review/authorization).

---

## Phase 1: Intake & Classification

- [ ] Open and review the approval request in `/Needs_Action`
- [ ] Identify the type of approval needed:
  - [ ] Expense/Financial (>$50)
  - [ ] Process/Procedure change
  - [ ] Access/Permission request
  - [ ] Policy exception
  - [ ] Other (specify): ___________
- [ ] Identify the requester and their role
- [ ] Note the submission date and any deadline
- [ ] Determine approval authority required (who can approve)

---

## Phase 2: Evaluation

- [ ] Review all supporting documentation
- [ ] Verify the request aligns with company policies
- [ ] Assess risks or implications of approval
- [ ] Check for any missing information
- [ ] Consult with relevant stakeholders if needed
- [ ] Document any conditions or stipulations for approval

---

## Phase 3: Decision

- [ ] Make approval decision:
  - [ ] **Approved** — proceed to Phase 4a
  - [ ] **Approved with Conditions** — document conditions, proceed to Phase 4a
  - [ ] **Rejected** — document reasons, proceed to Phase 4b
  - [ ] **More Info Needed** — request clarification, return to requester
- [ ] Record decision date and approver name
- [ ] Add decision notes/justification

---

## Phase 4a: If Approved

- [ ] Notify requester of approval
- [ ] Include any conditions or next steps
- [ ] Provide approval reference/ticket number (if applicable)
- [ ] Move approval request to `/Done`
- [ ] If expense-related, ensure invoice moves to `/Accounting` after payment
- [ ] Log approval in `/Logs`

---

## Phase 4b: If Rejected

- [ ] Notify requester of rejection
- [ ] Provide clear reasoning for rejection
- [ ] Suggest alternatives or resubmission guidance (if applicable)
- [ ] Move approval request to `/Done` (rejected items still archived)
- [ ] Log rejection in `/Logs`

---

## Phase 5: Follow-Up (If More Info Needed)

- [ ] Contact requester for clarification
- [ ] Specify what information is missing
- [ ] Set a reasonable deadline for response
- [ ] Keep file in `/Needs_Action` or move to `/Pending_Approval` while waiting
- [ ] Resume at Phase 2 once info received

---

## Quick Reference

| Step | Action | Destination |
|------|--------|-------------|
| 1 | Classify request | `/Needs_Action` |
| 2 | Evaluate request | — |
| 3 | Make decision | — |
| 4a | If approved → notify & archive | `/Done` |
| 4b | If rejected → notify & archive | `/Done` |
| 5 | If info needed → request & wait | `/Pending_Approval` |

---

## Approval Decision Template

```markdown
## Approval Decision

**Request:** [Brief description]
**Requester:** [Name]
**Approver:** [Name]
**Date:** [YYYY-MM-DD]

**Decision:** [Approved / Approved with Conditions / Rejected]

**Conditions/Notes:**
- [List any conditions or notes]

**Next Steps:**
- [List any follow-up actions]
```

---

*Version: 1.0 | Aligned with Company Handbook v1.0*
