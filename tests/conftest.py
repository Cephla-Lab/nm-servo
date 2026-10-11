"""
Pytest configuration
"""

# tests/integration/ holds hardware scripts that open a serial port and move
# motors. They are run directly, e.g. `python tests/integration/test_z4_motion.py`,
# and must never be picked up by a plain `pytest` run.
collect_ignore = ["integration"]
