"""External providers behind interfaces with fake implementations (NFR-10).

sms, maps, payments, push and storage each expose a Protocol, a fake and a real adapter, plus
``get_*`` / ``set_*`` functions so tests can swap implementations.
"""
