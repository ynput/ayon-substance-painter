

def cleanup_ayon_qt_widgets():
    """
        Workaround for Substance failing to shut down correctly
        when a Qt window was still open at the time of shutting down.

    """
    # TODO: Create a more reliable method to close down all AYON Qt widgets
    from qtpy import QtWidgets, shiboken
    import substance_painter.ui

    # Kill AYON Qt widgets
    print("Killing AYON Qt widgets..")
    for widget in QtWidgets.QApplication.topLevelWidgets():
        # Deleting a parent also deletes its dialogs listed here
        if not shiboken.isValid(widget):
            continue
        if widget.__module__.startswith("ayon_"):
            print(f"Deleting widget: {widget.__class__.__name__}")
            substance_painter.ui.delete_ui_element(widget)


def start_plugin():
    from ayon_core.pipeline import install_host
    from ayon_substancepainter.api import SubstanceHost
    install_host(SubstanceHost())


def close_plugin():
    from ayon_core.pipeline import uninstall_host
    cleanup_ayon_qt_widgets()
    uninstall_host()


if __name__ == "__main__":
    start_plugin()
