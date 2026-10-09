"""Events published by identity.

* ``user.registered`` {user_id, phone} — first successful OTP verification (profiles creates a profile).
* ``user.role_requested`` {user_id, role} — a customer asked to become a seller or rider.
* ``user.role_approved`` / ``user.role_suspended`` / ``user.role_pending`` {user_id, role, actor}.
"""
