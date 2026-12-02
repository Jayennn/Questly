"""The inbox, and the devices that can receive a push.

`Notification` is the durable record and the only thing the API reads;
`PushDevice` is the delivery address, one row per physical device.
"""

from .notification import SEQ_SEQUENCE, Notification, PushDevice

__all__ = ["SEQ_SEQUENCE", "Notification", "PushDevice"]
