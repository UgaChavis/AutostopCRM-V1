"""Wait for the real async vehicle action, including cold module loading."""


def await_client_vehicle_action(page, selector="[data-client-vehicle-save]"):
    button = page.locator(selector).first
    button.wait_for(state="visible")
    if not button.is_enabled():
        raise AssertionError("vehicle action is disabled")
    button.evaluate(
        """async target => {
          await handleClientVehiclesClick({target, preventDefault() {}});
        }"""
    )


def vehicle_warning_after_board_refresh(page):
    # The connection line belongs to the board. An open editor must keep its own warning.
    page.evaluate("updateSnapshotStatusLine()")
    warning = page.locator(
        '[data-client-vehicle-editor] [data-client-vehicle-feedback][role="alert"]'
    )
    if not warning.is_visible():
        raise AssertionError("vehicle warning is not visible in the open editor")
    return warning.inner_text()
