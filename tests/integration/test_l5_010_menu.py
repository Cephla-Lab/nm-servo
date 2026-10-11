#!/usr/bin/env python3
"""
TC-L5-010: Menu functionality test

Test the main window menu functionality:
- File menu (Exit)
- Connection menu (Connect/Disconnect)
- Control menu (Enable/Disable/Stop/Quick Stop/Home)
- Help menu (About)
"""

import sys
import time

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QAction, QApplication, QMenu, QMenuBar

# Add project path
sys.path.insert(0, "/home/hds/codes/ServoMotorCreate/CreateServoMotor")

from app.main_window import MainWindow


def run_test():
    """Run the test"""
    app = QApplication(sys.argv)

    print("=" * 60)
    print("TC-L5-010: Menu functionality test")
    print("=" * 60)

    test_results = []

    # Create main window
    window = MainWindow()
    window.show()

    # Process events
    QApplication.processEvents()
    time.sleep(0.5)

    # ==================== Test 1: Check menu bar ====================
    print("\n[Test 1] Check menu bar...")

    menubar = window.menuBar()
    if menubar:
        print(f"  ✓ Menu bar exists")

        # Get all menus
        menus = []
        for action in menubar.actions():
            if action.menu():
                menus.append(action.text())

        print(f"  Menu items: {menus}")
        test_results.append(("Check menu bar", len(menus) >= 4))
    else:
        print(f"  ✗ Menu bar does not exist")
        test_results.append(("Check menu bar", False))

    # ==================== Test 2: File menu ====================
    print("\n[Test 2] File menu...")

    file_menu = None
    for action in menubar.actions():
        if "File" in action.text():
            file_menu = action.menu()
            break

    if file_menu:
        print(f"  ✓ File menu exists")

        # Find the exit action
        exit_action = None
        for action in file_menu.actions():
            if "E&xit" in action.text():
                exit_action = action
                break

        if exit_action:
            print(f"  ✓ Exit action exists")
            print(f"    Text: {exit_action.text()}")
            print(f"    Shortcut: {exit_action.shortcut().toString()}")
            test_results.append(("File menu", True))
        else:
            print(f"  ✗ Exit action does not exist")
            test_results.append(("File menu", False))
    else:
        print(f"  ✗ File menu does not exist")
        test_results.append(("File menu", False))

    # ==================== Test 3: Connection menu ====================
    print("\n[Test 3] Connection menu...")

    connect_menu = None
    for action in menubar.actions():
        if "Connect" in action.text():
            connect_menu = action.menu()
            break

    if connect_menu:
        print(f"  ✓ Connection menu exists")

        # Check the connect and disconnect actions
        connect_action = None
        disconnect_action = None

        for action in connect_menu.actions():
            text = action.text()
            if "Connect" in text and "Disconnect" not in text:
                connect_action = action
            elif "Disconnect" in text:
                disconnect_action = action

        actions_found = []
        if connect_action:
            actions_found.append(f"Connect ({connect_action.shortcut().toString()})")
        if disconnect_action:
            actions_found.append(f"Disconnect ({disconnect_action.shortcut().toString()})")

        print(f"  Actions: {actions_found}")
        test_results.append(
            ("Connection menu", connect_action is not None and disconnect_action is not None)
        )
    else:
        print(f"  ✗ Connection menu does not exist")
        test_results.append(("Connection menu", False))

    # ==================== Test 4: Control menu ====================
    print("\n[Test 4] Control menu...")

    control_menu = None
    for action in menubar.actions():
        if "C&ontrol" in action.text():
            control_menu = action.menu()
            break

    if control_menu:
        print(f"  ✓ Control menu exists")

        # Check the control actions
        control_actions = []
        for action in control_menu.actions():
            if not action.isSeparator():
                shortcut = action.shortcut().toString()
                if shortcut:
                    control_actions.append(f"{action.text()} ({shortcut})")
                else:
                    control_actions.append(action.text())

        print(f"  Number of actions: {len(control_actions)}")
        for a in control_actions:
            print(f"    - {a}")

        # Should have at least: enable, disable, stop, quick stop, home
        test_results.append(("Control menu", len(control_actions) >= 5))
    else:
        print(f"  ✗ Control menu does not exist")
        test_results.append(("Control menu", False))

    # ==================== Test 5: Help menu ====================
    print("\n[Test 5] Help menu...")

    help_menu = None
    for action in menubar.actions():
        if "Help" in action.text():
            help_menu = action.menu()
            break

    if help_menu:
        print(f"  ✓ Help menu exists")

        # Find the about action
        about_action = None
        for action in help_menu.actions():
            if "About" in action.text():
                about_action = action
                break

        if about_action:
            print(f"  ✓ About action exists")
            print(f"    Text: {about_action.text()}")
            test_results.append(("Help menu", True))
        else:
            print(f"  ✗ About action does not exist")
            test_results.append(("Help menu", False))
    else:
        print(f"  ✗ Help menu does not exist")
        test_results.append(("Help menu", False))

    # ==================== Test 6: Shortcut check ====================
    print("\n[Test 6] Shortcut check...")

    expected_shortcuts = {
        "Exit": "Ctrl+Q",
        "Connect": "Ctrl+O",
        "Disconnect": "Ctrl+D",
        "Enable": "Ctrl+E",
        "Stop": "Space",
        "Quick Stop": "Escape",
        "Home": "Ctrl+H",
    }

    shortcuts_found = {}
    all_menus = [file_menu, connect_menu, control_menu, help_menu]

    for menu in all_menus:
        if menu:
            for action in menu.actions():
                text = action.text().replace("&", "")
                shortcut = action.shortcut().toString()
                if shortcut:
                    # Simplified text matching
                    for key in expected_shortcuts:
                        if key in text:
                            shortcuts_found[key] = shortcut
                            break

    print(f"  Shortcuts found:")
    for name, shortcut in shortcuts_found.items():
        expected = expected_shortcuts.get(name, "")
        match = "✓" if shortcut == expected else "✗"
        print(f"    {match} {name}: {shortcut} (expected: {expected})")

    # Check whether all key shortcuts exist
    key_shortcuts = ["Exit", "Connect", "Enable", "Stop", "Home"]
    all_found = all(k in shortcuts_found for k in key_shortcuts)
    test_results.append(("Shortcut check", all_found))

    # ==================== Test 7: Status bar check ====================
    print("\n[Test 7] Status bar check...")

    statusbar = window.statusBar()
    if statusbar:
        message = statusbar.currentMessage()
        print(f"  ✓ Status bar exists")
        print(f"  Current message: {message}")
        test_results.append(("Status bar check", True))
    else:
        print(f"  ✗ Status bar does not exist")
        test_results.append(("Status bar check", False))

    # ==================== Test 8: Window title and size ====================
    print("\n[Test 8] Window title and size...")

    title = window.windowTitle()
    size = window.size()
    min_size = window.minimumSize()

    print(f"  Window title: {title}")
    print(f"  Window size: {size.width()} x {size.height()}")
    print(f"  Minimum size: {min_size.width()} x {min_size.height()}")

    if "NiMotion" in title and size.width() >= 1024 and size.height() >= 700:
        print(f"  ✓ Window configuration correct")
        test_results.append(("Window title and size", True))
    else:
        print(f"  ✗ Window configuration abnormal")
        test_results.append(("Window title and size", False))

    # ==================== Test 9: Panel existence check ====================
    print("\n[Test 9] Panel existence check...")

    panels = {
        "Connection panel": hasattr(window, "_connection_panel")
        and window._connection_panel is not None,
        "Axis selection panel": hasattr(window, "_axis_panel") and window._axis_panel is not None,
        "Status panel": hasattr(window, "_status_panel") and window._status_panel is not None,
        "Motion control panel": hasattr(window, "_motion_panel")
        and window._motion_panel is not None,
        "Parameter panel": hasattr(window, "_parameter_panel")
        and window._parameter_panel is not None,
    }

    all_panels_exist = True
    for name, exists in panels.items():
        symbol = "✓" if exists else "✗"
        print(f"  {symbol} {name}: {'exists' if exists else 'missing'}")
        if not exists:
            all_panels_exist = False

    test_results.append(("Panel existence check", all_panels_exist))

    # ==================== Cleanup ====================
    print("\n[Cleanup] Closing window...")

    window.close()
    QApplication.processEvents()
    print("  Window closed")

    # ==================== Test summary ====================
    print("\n" + "=" * 60)
    print("Test results summary")
    print("=" * 60)

    passed = 0
    for name, result in test_results:
        status = "PASS" if result else "FAIL"
        symbol = "✓" if result else "✗"
        print(f"  {symbol} {name}: {status}")
        if result:
            passed += 1

    print("-" * 60)
    print(f"Total: {passed}/{len(test_results)} passed")
    print("=" * 60)

    return test_results


if __name__ == "__main__":
    results = run_test()

    # Generate test report
    passed = sum(1 for _, r in results if r)
    total = len(results)

    report = f"""# Test report: TC-L5-010 Menu functionality test

## Test information

| Item | Content |
|------|------|
| Test case ID | TC-L5-010 |
| Test name | Menu functionality test |
| Test layer | Layer 5 - Application layer (GUI) |
| Test date | 2026-01-12 |
| Test environment | PyQt5 GUI application |

---

## Test purpose

Verify the main window menu functionality:
- File menu (Exit)
- Connection menu (Connect/Disconnect)
- Control menu (Enable/Disable/Stop/Quick Stop/Home)
- Help menu (About)
- Shortcuts
- Status bar
- Window configuration

---

## Test results summary

| No. | Test item | Result | Notes |
|------|--------|------|------|
"""

    for i, (name, result) in enumerate(results, 1):
        status = "**PASS**" if result else "**FAIL**"
        report += f"| {i} | {name} | {status} | |\n"

    report += f"""
**Total: {passed}/{total} passed, pass rate {passed*100//total if total > 0 else 0}%**

---

## Conclusion

**Test result: {"PASS" if passed == total else "PARTIAL PASS"}**

TC-L5-010 menu functionality test {"all passed" if passed == total else f"passed {passed}/{total}"}.

---

*Test report generated on 2026-01-12*
"""

    # Save report
    report_path = "/home/hds/codes/ServoMotorCreate/CreateServoMotor/docs/test_results/TC-L5-010_Menu_Function_Test.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"\nTest report saved to: {report_path}")
