# Copyright (c) 2026, Barrie's Ski and Sports and Contributors
# See license.txt

from unittest.mock import MagicMock, patch

import pymssql
from frappe.tests import IntegrationTestCase, UnitTestCase

from bullwheel.database.doctype.sql_server.sql_server import test_connection as run_connection_test


# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]



class IntegrationTestSQLServer(IntegrationTestCase):
	"""
	Integration tests for SQLServer.
	Use this class for testing interactions between multiple components.
	"""

	pass


class UnitTestConnectionTest(UnitTestCase):
	"""The Test Connection button reports the result in a message, whether or not it connects."""

	def _message_title(self, **connect_behavior):
		"""Run the test with pymssql replaced, and return the title of the message shown."""
		server_document = MagicMock(server_name="ascend.example", database_name="Ascend")
		with (
			patch("bullwheel.database.doctype.sql_server.sql_server.frappe.get_doc", return_value=server_document),
			patch("bullwheel.database.doctype.sql_server.sql_server.frappe.msgprint") as fake_msgprint,
			patch("bullwheel.database.SQLServer.get_decrypted_password", return_value="secret"),
			patch("bullwheel.database.SQLServer.pymssql.connect", **connect_behavior),
		):
			run_connection_test(doc='{"name": "Ascend"}')
		fake_msgprint.assert_called_once()
		return fake_msgprint.call_args.kwargs["title"]

	def test_failure_is_shown_instead_of_raised(self):
		title = self._message_title(side_effect=pymssql.OperationalError("unreachable"))
		self.assertEqual(title, "Connection Test Failed")

	def test_success_is_shown(self):
		self.assertEqual(self._message_title(return_value=MagicMock()), "Success")
