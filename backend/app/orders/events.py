"""Orders publish (via the state machine) ``order.status_changed`` and ``order.<status>`` for every
transition, plus ``order.placed``. Payloads carry order_id, code, store_id, customer_id,
payment_method, total, from_status, to_status, actor_user_id and reason.

Consumers: payments (order.accepted), delivery (order.ready_for_pickup), notifications, tracking
(SSE fan-out), ledger (order.delivered / partially_delivered / returned), recommendations.
"""
