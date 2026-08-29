"""Store-wide policy documents for OmniGuide agent to reference during conversation."""

RETURN_POLICY = """
OmniGuide Return Policy:
1. Returns are allowed within 30 days of actual delivery.
2. Returned items must be in original condition and packaging.
3. Prepaid return shipping labels are generated automatically for eligible items under $100.
4. Returns for high-value items (above $100) are subject to manual manager review and require a support ticket escalation.
5. Refunds are initiated once the return is authorized or received. It usually takes 3-5 business days for the credit to appear on the bank statement.
"""

SHIPPING_POLICY = """
OmniGuide Shipping & Delivery Policy:
1. Orders are processed within 1-2 business days.
2. Standard shipping takes 3-7 business days. Express shipping takes 1-2 business days.
3. Tracking numbers are provided for all shipped orders.
4. If a package is marked delivered but you have not received it, please notify us immediately. If tracking shows it is lost in transit, we can issue an automatic refund for items under $100.
"""

CANCELLATION_POLICY = """
OmniGuide Order Cancellation Policy:
1. Orders can be cancelled at any time before they enter 'shipped' status (i.e. only when 'placed' or 'processing').
2. Once an order is shipped, it cannot be cancelled. It must be processed as a standard return after delivery.
3. Cancellations are free and refunds are processed automatically and immediately back to the original payment method.
"""

ALL_POLICIES = f"""
--- RETURN POLICY ---
{RETURN_POLICY}

--- SHIPPING & DELIVERY POLICY ---
{SHIPPING_POLICY}

--- CANCELLATION POLICY ---
{CANCELLATION_POLICY}
"""
