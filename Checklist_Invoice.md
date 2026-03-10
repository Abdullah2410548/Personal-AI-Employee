# Checklist_Invoice

**Purpose:** Process files in `/Needs_Action` involving monetary transactions **over $50**.

> ⚠️ **Rule:** Per Company Handbook, all expenses over $50 require approval before proceeding.

---

## Phase 1: Initial Assessment

- [ ] Identify the invoice/file in `/Needs_Action`
- [ ] Verify the amount exceeds $50
- [ ] Determine the vendor/sender and service/product
- [ ] Check if this is a recurring or one-time expense
- [ ] Confirm the invoice date and payment due date

---

## Phase 2: Documentation & Verification

- [ ] Review invoice details (line items, quantities, rates)
- [ ] Match invoice against any related purchase orders or contracts
- [ ] Verify the expense is legitimate and business-related
- [ ] Check for any discrepancies or errors
- [ ] Note the appropriate accounting category (for `/Accounting` folder)

---

## Phase 3: Approval Workflow

- [ ] **Create approval request** in `/Pending_Approval` folder
- [ ] Include in approval request:
  - [ ] Invoice amount and vendor name
  - [ ] Business justification for the expense
  - [ ] Due date and any late payment implications
  - [ ] Reference to original invoice file location
- [ ] **Wait for approval** before proceeding with payment
- [ ] Document approval confirmation (who approved, when)

---

## Phase 4: Payment Processing

- [ ] Confirm approval has been granted
- [ ] Process payment through appropriate channel
- [ ] Record payment date and transaction reference
- [ ] Save payment confirmation/receipt

---

## Phase 5: Filing & Archival

- [ ] Move original invoice to `/Accounting` folder
- [ ] File in appropriate subfolder (e.g., by vendor, month, or category)
- [ ] Update any expense tracking logs in `/Logs`
- [ ] Move approval request to `/Done` after payment complete
- [ ] Log this activity in `/Logs`

---

## Quick Reference

| Step | Action | Destination |
|------|--------|-------------|
| 1 | Identify invoice >$50 | `/Needs_Action` |
| 2 | Create approval request | `/Pending_Approval` |
| 3 | Wait for approval | — |
| 4 | Process payment | — |
| 5 | Archive invoice | `/Accounting` |
| 6 | Archive approval doc | `/Done` |

---

*Version: 1.0 | Aligned with Company Handbook v1.0*
