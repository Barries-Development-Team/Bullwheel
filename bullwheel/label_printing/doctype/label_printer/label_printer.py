# Copyright (c) 2026, Barrie's Ski and Sports and contributors
# For license information, please see license.txt

import re

from frappe.model.document import Document

IPV4_ADDRESS_PATTERN = re.compile(r"[0-9]{1,3}(\.[0-9]{1,3}){3}")


def normalize_ip_address(address: str | None) -> str | None:
	"""Strip leading zeros from each octet of a dotted IPv4 address, so the zero-padded
	form shown in printer network configurations (192.168.010.178) is stored as
	192.168.10.178. Left padded, the socket layer reads those octets as octal and
	connects to the wrong host. Anything else, such as a hostname, is only trimmed."""
	if not address:
		return address

	address = address.strip()
	if not IPV4_ADDRESS_PATTERN.fullmatch(address):
		return address
	return ".".join(str(int(octet)) for octet in address.split("."))


class LabelPrinter(Document):
	def validate(self):
		"""Normalize both print target addresses before they are saved."""
		self.ip = normalize_ip_address(self.ip)
		self.connected_computer_address = normalize_ip_address(self.connected_computer_address)
