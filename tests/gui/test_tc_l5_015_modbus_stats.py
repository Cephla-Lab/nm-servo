#!/usr/bin/env python3
"""
TC-L5-015: Modbus statistics test

Tests the statistics functionality of ModbusDebugPanel:
- Counter tracking (_tx_count, _rx_count, _err_count)
- Statistics update (_update_stats)
- Statistics reset (_reset_stats)
- Success rate calculation
"""

import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from app.widgets.modbus_debug_panel import ModbusDebugPanel  # noqa: E402
from servo_service import ServoService  # noqa: E402

# Under pytest, the pytest-qt `qapp` fixture provides the QApplication that
# main() creates when this file is run directly.
pytestmark = pytest.mark.usefixtures("qapp")


def test_initial_stats():
    """Test the initial statistics state"""
    print("\n--- Test initial statistics state ---")

    service = ServoService()
    panel = ModbusDebugPanel(service)

    # Verify initial counters
    assert panel._tx_count == 0, f"initial tx_count should be 0, actual: {panel._tx_count}"
    assert panel._rx_count == 0, f"initial rx_count should be 0, actual: {panel._rx_count}"
    assert panel._err_count == 0, f"initial err_count should be 0, actual: {panel._err_count}"

    # Verify the initial statistics label
    stats_text = panel._stats_label.text()
    assert "TX: 0" in stats_text, f"should contain 'TX: 0': {stats_text}"
    assert "RX: 0" in stats_text, f"should contain 'RX: 0': {stats_text}"
    assert "Errors: 0" in stats_text, f"should contain 'Errors: 0': {stats_text}"
    assert "Success: --" in stats_text, f"should contain 'Success: --': {stats_text}"

    print("  ✓ Initial counters are all 0")
    print("  ✓ Initial statistics label displays correctly")


def test_update_stats():
    """Test the statistics update functionality"""
    print("\n--- Test statistics update functionality ---")

    service = ServoService()
    panel = ModbusDebugPanel(service)

    # Test 1: set counters and update
    panel._tx_count = 10
    panel._rx_count = 8
    panel._err_count = 2
    panel._update_stats()

    stats_text = panel._stats_label.text()
    assert "TX: 10" in stats_text, f"should contain 'TX: 10': {stats_text}"
    assert "RX: 8" in stats_text, f"should contain 'RX: 8': {stats_text}"
    assert "Errors: 2" in stats_text, f"should contain 'Errors: 2': {stats_text}"
    # success rate = 8/10 * 100 = 80.0%
    assert "Success: 80.0%" in stats_text, f"should contain 'Success: 80.0%': {stats_text}"

    print("  ✓ Counter values updated correctly in the label")
    print("  ✓ Success rate computed correctly (80.0%)")

    # Test 2: a different success rate
    panel._tx_count = 3
    panel._rx_count = 2
    panel._err_count = 1
    panel._update_stats()

    stats_text = panel._stats_label.text()
    # success rate = 2/3 * 100 = 66.666...%
    assert "66.7%" in stats_text, f"should contain about 66.7%: {stats_text}"

    print("  ✓ Success rate computed correctly (66.7%)")

    # Test 3: 100% success rate
    panel._tx_count = 5
    panel._rx_count = 5
    panel._err_count = 0
    panel._update_stats()

    stats_text = panel._stats_label.text()
    assert "Success: 100.0%" in stats_text, f"should contain 'Success: 100.0%': {stats_text}"

    print("  ✓ 100% success rate computed correctly")


def test_reset_stats():
    """Test the statistics reset functionality"""
    print("\n--- Test statistics reset functionality ---")

    service = ServoService()
    panel = ModbusDebugPanel(service)

    # Set some counts
    panel._tx_count = 100
    panel._rx_count = 95
    panel._err_count = 5
    panel._update_stats()

    # Verify the state after setting
    assert panel._tx_count == 100
    assert panel._rx_count == 95
    assert panel._err_count == 5

    # Perform reset
    panel._reset_stats()

    # Verify the state after reset
    assert panel._tx_count == 0, f"after reset tx_count should be 0, actual: {panel._tx_count}"
    assert panel._rx_count == 0, f"after reset rx_count should be 0, actual: {panel._rx_count}"
    assert panel._err_count == 0, f"after reset err_count should be 0, actual: {panel._err_count}"

    # Verify the label was also updated
    stats_text = panel._stats_label.text()
    assert "TX: 0" in stats_text, f"after reset should contain 'TX: 0': {stats_text}"
    assert "RX: 0" in stats_text, f"after reset should contain 'RX: 0': {stats_text}"
    assert "Errors: 0" in stats_text, f"after reset should contain 'Errors: 0': {stats_text}"
    assert "Success: --" in stats_text, f"after reset should contain 'Success: --': {stats_text}"

    print("  ✓ All counters reset to 0")
    print("  ✓ Statistics label updated correctly")


def test_stats_label_format():
    """Test the statistics label format"""
    print("\n--- Test statistics label format ---")

    service = ServoService()
    panel = ModbusDebugPanel(service)

    # Expected format: "TX: X  RX: Y  Errors: Z  Success: N%"
    expected_format_parts = ["TX:", "RX:", "Errors:", "Success:"]

    stats_text = panel._stats_label.text()
    for part in expected_format_parts:
        assert part in stats_text, f"stats label should contain '{part}': {stats_text}"

    print("  ✓ Label format contains all required parts")

    # Verify the label style
    style = panel._stats_label.styleSheet()
    assert "color" in style.lower(), f"label should have a color style: {style}"

    print("  ✓ Label has a color style")


def test_zero_division():
    """Test division-by-zero handling"""
    print("\n--- Test division-by-zero handling ---")

    service = ServoService()
    panel = ModbusDebugPanel(service)

    # When tx_count = 0, no division-by-zero error should occur
    panel._tx_count = 0
    panel._rx_count = 0
    panel._err_count = 0

    # This should not raise an exception
    try:
        panel._update_stats()
    except ZeroDivisionError:
        assert False, "a division-by-zero error should not occur"

    stats_text = panel._stats_label.text()
    assert (
        "Success: --" in stats_text
    ), f"when tx=0 the success rate should display '--': {stats_text}"

    print("  ✓ Division-by-zero protection works")
    print("  ✓ Displays '--' when tx=0")


def main():
    """Run all tests"""
    # Create the application instance (must happen before creating Qt widgets)
    app = QApplication(sys.argv)  # noqa: F841 - must stay alive while widgets exist

    print("=" * 60)
    print("TC-L5-015: Modbus statistics test")
    print("=" * 60)

    tests = [
        ("Initial statistics state", test_initial_stats),
        ("Statistics update functionality", test_update_stats),
        ("Statistics reset functionality", test_reset_stats),
        ("Statistics label format", test_stats_label_format),
        ("Division-by-zero handling", test_zero_division),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            test_func()
            passed += 1
            print(f"\n✓ {name} test passed")
        except AssertionError as e:
            failed += 1
            print(f"\n✗ {name} test failed: {e}")
        except Exception as e:
            failed += 1
            print(f"\n✗ {name} test error: {e}")

    print("\n" + "=" * 60)
    print(f"Test results: {passed}/{len(tests)} passed")
    if failed == 0:
        print("TC-L5-015: PASSED")
    else:
        print(f"TC-L5-015: FAILED ({failed} failed)")
    print("=" * 60)

    return failed == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
