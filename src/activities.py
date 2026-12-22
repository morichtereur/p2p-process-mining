"""The 24 of 42 activities that count as rework: everything that only fires when a
case leaves the expected purchase-to-pay flow. This list is a judgement, and every
touchless and rework figure in the README depends on it."""

REWORK_ACTIVITIES = [
    "Remove Payment Block",
    "Set Payment Block",
    "Block Purchase Order Item",
    "Reactivate Purchase Order Item",
    "Delete Purchase Order Item",
    "Change Quantity",
    "Change Price",
    "Change Currency",
    "Change Storage Location",
    "Change Delivery Indicator",
    "Change Final Invoice Indicator",
    "Change payment term",
    "Change Rejection Indicator",
    "Change Approval for Purchase Order",
    "Cancel Goods Receipt",
    "Cancel Invoice Receipt",
    "Cancel Subsequent Invoice",
    "Record Subsequent Invoice",
    "Vendor creates debit memo",
    "Update Order Confirmation",
    "SRM: Incomplete",
    "SRM: Held",
    "SRM: Deleted",
    "SRM: Transfer Failed (E.Sys.)",
]
