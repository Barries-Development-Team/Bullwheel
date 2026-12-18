// Copyright (c) 2026, Barrie's Ski and Sports and contributors
// For license information, please see license.txt

// Shared label-printing helpers. Registered on the `bullwheel.printing` namespace
// rather than exported, because this bundle is loaded through `app_include_js` —
// DocType scripts have no way to import from it.

frappe.provide('bullwheel.printing');

const DEFAULT_BUTTON_GROUP = 'Print Labels';
const DEFAULT_PRINT_METHOD = 'bullwheel.label_printing.print_labels';
// The Bullwheel Print Service's HTTP endpoint on the user's own machine, used by Label
// Printers with the Browser connection method. Must match the service's HTTP port — which
// cannot be 9100, since the service already listens there on raw TCP for USB printers.
const BROWSER_PRINT_SERVICE_URL = 'http://127.0.0.1:9110/print';
// Bucket name for frappe.model.user_settings — not a real DocType, just a per-user
// settings namespace, keyed by print media type so one remembered printer can serve
// every slot that shares that media (see show_print_dialog).
const PRINTER_SETTINGS_DOCTYPE = 'Label Printer';
// Bullwheel Settings ▸ Printing ▸ Labels slot used by show_charger_tag_dialog.
const CHARGER_TAG_SLOT = 'charger_tag';
// Most charger numbers one print may cover, so a mistyped range cannot empty a label roll.
// Keep in step with MAXIMUM_CHARGER_TAG_NUMBERS in label_printing/__init__.py.
const MAXIMUM_CHARGER_TAG_NUMBERS = 500;

// ── Items contract ──────────────────────────────────────────────────────────────
//
// `items` may be given as any of:
//   • omitted                                  → the form's own document (form buttons only)
//   • 'DOCNAME'                                → one item
//   • ['DOCNAME-A', 'DOCNAME-B']               → many items
//   • [{doctype?, name, quantity?, label?}]    → full form
//   • a (possibly async) callback returning any of the above; receives `frm`
//
// Per item: `doctype` defaults to the top-level `doctype` argument (which defaults
// to the form's / list view's own doctype); `quantity` defaults to 1 and is editable
// in the print dialog; `label` is display-only dialog text (defaults to `name`) and
// is never sent to the server.
//
// Wire format sent to the server:
//   {printer_name, slot, doctype, items: [{doctype?, name, quantity}]}
//
// Items on a Resolved doctype (one whose controller declares LABEL_RESOLUTION_FIELD)
// are followed to their Native document server-side — callers pass whatever
// identifiers are already in scope, with no extra round trips.

function resolve_value(source, frm, fallback) {
	// A target may be given as a plain value or as a callback, and a callback may
	// return a promise. This lets a caller whose target is not known until click
	// time — a selected grid row, for example — defer resolution instead of
	// capturing a stale value at refresh. An omitted target falls back to the
	// form's own document.
	if (source === undefined) {
		return Promise.resolve(fallback);
	}

	return Promise.resolve(typeof source === 'function' ? source(frm) : source);
}

function normalize_items(items) {
	// Accept every shape the items contract allows and return a uniform
	// [{doctype?, name, quantity, label}] array, dropping empty entries.
	if (!items) {
		return [];
	}
	if (!Array.isArray(items)) {
		items = [items];
	}

	return items
		.map((item) => {
			if (typeof item === 'string') {
				item = { name: item };
			}
			return item && item.name
				? {
						doctype: item.doctype,
						name: item.name,
						quantity: cint(item.quantity) || 1,
						label: item.label || item.name,
					}
				: null;
		})
		.filter(Boolean);
}

async function prepare_printer_picker(slot) {
	// Build the Label Printer dialog field shared by every print dialog. Returns the
	// field definition plus `remember(printer_name)`, to be called when the user prints.
	//
	// The picker is filtered to the label's recommended media (when set)
	// plus enabled printers only, and pre-filled with the last printer the user
	// printed with for that media type — remembered per user, per media type,
	// since one physical printer often serves several slots that share a media
	// type (e.g. Ascend Tag and Warehouse Location are both Direct Thermal).
	const [recommended_media, saved_printers] = await Promise.all([
		frappe.call({ method: 'bullwheel.label_printing.get_recommended_print_media', args: { slot } })
			.then((response) => response.message),
		frappe.model.user_settings.get(PRINTER_SETTINGS_DOCTYPE),
	]);

	let selected_printer_info = null;
	let default_printer;
	const last_printer = recommended_media && saved_printers[recommended_media];
	if (last_printer) {
		const printer_info = await frappe.db.get_value('Label Printer', last_printer, ['disabled', 'type'])
			.then((response) => response.message);
		if (printer_info && !printer_info.disabled && printer_info.type === recommended_media) {
			default_printer = last_printer;
			selected_printer_info = printer_info;
		}
	}

	const field = {
		label: __('Printer'),
		fieldname: 'printer',
		fieldtype: 'Link',
		options: 'Label Printer',
		reqd: 1,
		default: default_printer,
		get_query: () => ({
			filters: {
				disabled: 0,
				...(recommended_media ? { type: recommended_media } : {}),
			},
		}),
		async onchange() {
			const printer_name = this.get_value();
			if (!printer_name) {
				selected_printer_info = null;
				return;
			}
			selected_printer_info = await frappe.db
				.get_value('Label Printer', printer_name, ['disabled', 'type'])
				.then((response) => response.message);

			if (selected_printer_info.disabled) {
				frappe.show_alert({
					message: __('{0} is disabled and cannot be used for printing.', [printer_name]),
					indicator: 'orange',
				});
			} else if (recommended_media && selected_printer_info.type !== recommended_media) {
				frappe.show_alert({
					message: __('{0} is a {1} printer, but this label recommends {2}.', [
						printer_name,
						selected_printer_info.type,
						recommended_media,
					]),
					indicator: 'orange',
				});
			}
		},
	};

	const remember = (printer_name) => {
		// Fire-and-forget: remembering the choice for next time shouldn't delay
		// sending the print job.
		if (selected_printer_info && selected_printer_info.type) {
			frappe.model.user_settings.save(
				PRINTER_SETTINGS_DOCTYPE,
				selected_printer_info.type,
				printer_name
			);
		}
	};

	return { field, remember };
}

async function show_print_dialog({ title, items, slot, on_submit }) {
	// Ask which configured Label Printer to send to and let the user set a
	// per-item quantity. Deleting a row or setting its quantity to 0 both mean
	// "skip this item".
	const rows = items.map((item, index) => ({
		idx: index + 1,
		item_label: item.label,
		quantity: item.quantity,
		// Hidden keys ride along untouched: the grid hands back these same row
		// objects, so the doctype/name survive the user's quantity edits.
		doctype: item.doctype,
		docname: item.name,
	}));

	const printer_picker = await prepare_printer_picker(slot);

	const dialog = new frappe.ui.Dialog({
		title: __(title),
		fields: [
			printer_picker.field,
			{
				label: __('Items'),
				fieldname: 'items',
				fieldtype: 'Table',
				cannot_add_rows: true,
				in_place_edit: true,
				data: rows,
				get_data: () => rows,
				fields: [
					{
						label: __('Item'),
						fieldname: 'item_label',
						fieldtype: 'Data',
						in_list_view: 1,
						read_only: 1,
						columns: 7,
					},
					{
						label: __('Quantity'),
						fieldname: 'quantity',
						fieldtype: 'Int',
						in_list_view: 1,
						columns: 2,
						default: 1,
					},
				],
			},
		],
		primary_action_label: __('Print'),
		primary_action(values) {
			const printable_items = (values.items || [])
				.filter((row) => cint(row.quantity) > 0)
				.map((row) => ({
					doctype: row.doctype,
					name: row.docname,
					quantity: cint(row.quantity),
				}));

			if (!printable_items.length) {
				frappe.show_alert({
					message: __('Every item was removed or set to quantity 0 — nothing to print.'),
					indicator: 'orange',
				});
				return;
			}

			dialog.hide();
			printer_picker.remember(values.printer);
			on_submit(values.printer, printable_items);
		},
	});

	dialog.show();
}

// Exposed so callers with their own pre-flight logic (price sync, confirmation, etc.)
// can show the printer/quantity dialog directly instead of going through
// add_print_button, while still reusing its printer-memory and quantity-editing UX.
bullwheel.printing.show_print_dialog = show_print_dialog;

function charger_range_problem(first_number, last_number) {
	// Return why a charger number range cannot be printed, or null when it is valid.
	if (first_number < 1 || last_number < 1) {
		return __('Enter a first and last charger number of 1 or higher.');
	}
	if (last_number < first_number) {
		return __('The last charger number must not be lower than the first.');
	}
	if (last_number - first_number + 1 > MAXIMUM_CHARGER_TAG_NUMBERS) {
		return __('At most {0} charger numbers can be printed at once.', [MAXIMUM_CHARGER_TAG_NUMBERS]);
	}
	return null;
}

// Ask for a range of charger numbers and a quantity for each, then print one Charger Tag
// label per number. Chargers have no DocType, so this has its own dialog and server method
// instead of going through the items contract.
bullwheel.printing.show_charger_tag_dialog = async function () {
	const printer_picker = await prepare_printer_picker(CHARGER_TAG_SLOT);

	let dialog;
	let applied_range = '';
	let applied_quantity = 1;
	// The last non-empty set of rows, so edited quantities survive passing through an
	// invalid range (e.g. raising the first number before the last).
	let retained_rows = [];

	const show_warning = (message) => frappe.show_alert({ message, indicator: 'orange' });

	const set_rows = (rows) => {
		const grid = dialog.fields_dict.items.grid;
		grid.df.data = rows;
		grid.reset_grid();
	};

	// Bring the table in line with the fields above it, acting only on what changed so the
	// user's own quantity edits and row deletions are left alone. Returns the problem with
	// the range, or null. Runs on every field change and again on Print, because an Int
	// field's change may still be pending when Print is clicked straight from it.
	const synchronize_rows = () => {
		const grid = dialog.fields_dict.items.grid;
		const quantity_value = dialog.get_value('quantity_for_all');
		const is_quantity_blank = quantity_value === null || quantity_value === undefined || quantity_value === '';
		const quantity = is_quantity_blank ? applied_quantity : Math.max(cint(quantity_value), 0);
		if (quantity !== applied_quantity) {
			applied_quantity = quantity;
			retained_rows = [];
			set_rows(grid.get_data().map((row) => ({ ...row, quantity })));
		}

		const first_number = cint(dialog.get_value('first_number'));
		const last_number = cint(dialog.get_value('last_number'));
		const problem = charger_range_problem(first_number, last_number);
		const range = `${first_number}-${last_number}`;
		if (range === applied_range) {
			return problem;
		}
		applied_range = range;

		if (grid.get_data().length) {
			retained_rows = grid.get_data();
		}
		if (problem) {
			set_rows([]);
			return problem;
		}

		const quantities = new Map(retained_rows.map((row) => [row.number, row.quantity]));
		const rows = [];
		for (let number = first_number; number <= last_number; number++) {
			rows.push({
				idx: rows.length + 1,
				number: number,
				quantity: quantities.has(number) ? quantities.get(number) : applied_quantity,
			});
		}
		set_rows(rows);
		return null;
	};

	const on_field_change = () => {
		if (!dialog) {
			return;
		}
		const problem = synchronize_rows();
		// Stay quiet until both ends of the range have been filled in.
		if (problem && dialog.get_value('first_number') && dialog.get_value('last_number')) {
			show_warning(problem);
		}
	};

	dialog = new frappe.ui.Dialog({
		title: __('Print Charger Tags'),
		fields: [
			printer_picker.field,
			{ fieldtype: 'Section Break' },
			{
				label: __('First Number'),
				fieldname: 'first_number',
				fieldtype: 'Int',
				reqd: 1,
				onchange: on_field_change,
			},
			{ fieldtype: 'Column Break' },
			{
				label: __('Last Number'),
				fieldname: 'last_number',
				fieldtype: 'Int',
				reqd: 1,
				onchange: on_field_change,
			},
			{ fieldtype: 'Column Break' },
			{
				label: __('Quantity for All'),
				fieldname: 'quantity_for_all',
				fieldtype: 'Int',
				default: applied_quantity,
				description: __('Changing this sets every quantity in the table.'),
				onchange: on_field_change,
			},
			{ fieldtype: 'Section Break' },
			{
				label: __('Tags'),
				fieldname: 'items',
				fieldtype: 'Table',
				cannot_add_rows: true,
				in_place_edit: true,
				data: [],
				description: __('Delete a row or set its quantity to 0 to skip that number.'),
				fields: [
					{
						label: __('Number'),
						fieldname: 'number',
						fieldtype: 'Int',
						in_list_view: 1,
						read_only: 1,
						columns: 5,
					},
					{
						label: __('Quantity'),
						fieldname: 'quantity',
						fieldtype: 'Int',
						in_list_view: 1,
						columns: 4,
					},
				],
			},
		],
		primary_action_label: __('Print'),
		primary_action(values) {
			const problem = synchronize_rows();
			if (problem) {
				show_warning(problem);
				return;
			}

			// Read the grid rather than `values`, which was collected before synchronizing.
			const items = dialog.fields_dict.items.grid
				.get_data()
				.filter((row) => cint(row.quantity) > 0)
				.map((row) => ({ name: row.number, quantity: cint(row.quantity) }));
			if (!items.length) {
				show_warning(__('Every number was removed or set to quantity 0 — nothing to print.'));
				return;
			}

			dialog.hide();
			printer_picker.remember(values.printer);
			bullwheel.printing.send_print_request({
				method: 'bullwheel.label_printing.print_charger_tags',
				printer_name: values.printer,
				slot: CHARGER_TAG_SLOT,
				items: items,
				label: 'Charger Tags',
			});
		},
	});

	dialog.show();
};

// Send a print job for already-resolved items to an already-chosen printer. Exposed
// publicly for callers that have their own printer-selection UI and want to skip
// show_print_dialog entirely.
//
//   method       - whitelisted server action to call, e.g.
//                  'bullwheel.label_printing.print_labels'
//   printer_name - the Label Printer to send to (required)
//   slot         - Bullwheel Settings ▸ Printing ▸ Labels slot (required)
//   doctype      - default doctype for items that carry none
//   items        - [{doctype?, name, quantity}], already resolved — no items contract
//                  normalization is applied here
//   label        - text used in the "Sending {0}..." / "{0} sent" alerts (required)
//
// The returned promise resolves once the job has been fully handled — for a Browser
// printer, only after the local Bullwheel Print Service has answered — so callers can
// chain post-print work onto it.
bullwheel.printing.send_print_request = function ({ method, printer_name, slot, doctype, items, label }) {
	// One call carries everything: the server resolves each item to its Native
	// document, renders the slot's Zebra Printer Label per item, and transmits — or,
	// for a Browser printer, hands the ZPL back for this browser to forward.
	frappe.show_alert({ message: __('Sending {0}...', [__(label)]), indicator: 'blue' });
	return frappe
		.call({
			method: method,
			args: {
				printer_name: printer_name,
				slot: slot,
				doctype: doctype,
				items: items,
			},
		})
		.then((response) => report_print_outcome(response.message || {}, label));
};

async function report_print_outcome(result, label) {
	// Turn the server's print result into user feedback, forwarding Browser jobs to the
	// local Bullwheel Print Service first. Failures are reported, not rethrown, so
	// callers' post-print work still runs as it did before Browser printing existed.
	if (result.status === 'browser') {
		try {
			await send_to_browser_print_service({
				printer_name: result.printer,
				media_type: result.media_type,
				dpi: result.dpi,
				zpl: result.zpl,
			});
		} catch (error) {
			frappe.show_alert({ message: __('{0} failed to print', [__(label)]), indicator: 'red' });
			frappe.msgprint({
				title: __('Bullwheel Print Service Unavailable'),
				message: __(
					'Could not send the label to the Bullwheel Print Service at {0}. Make sure the service is running on this computer, and that {1} is configured as an allowed origin.<br><br>{2}',
					[BROWSER_PRINT_SERVICE_URL, window.location.origin, frappe.utils.escape_html(error.message)]
				),
				indicator: 'red',
			});
			return;
		}
	} else if (result.status === 'connection error') {
		frappe.show_alert({
			message: __('{0} failed: could not reach printer {1}', [__(label), result.printer]),
			indicator: 'red',
		});
		return;
	}

	frappe.show_alert({ message: __('{0} sent', [__(label)]), indicator: 'green' });
}

async function send_to_browser_print_service({ printer_name, media_type, dpi, zpl }) {
	// POST rendered ZPL to the Bullwheel Print Service on this machine, which forwards
	// it to the locally attached printer. Throws with a readable message when the
	// service is unreachable or rejects the job.
	let response;
	try {
		response = await fetch(BROWSER_PRINT_SERVICE_URL, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ printer_name, media_type, dpi, zpl }),
		});
	} catch (error) {
		throw new Error(__('The service could not be reached ({0}).', [error.message]));
	}

	if (!response.ok) {
		const response_text = await response.text().catch(() => '');
		throw new Error(
			__('The service rejected the job with HTTP {0}. {1}', [response.status, response_text])
		);
	}
}

// Add a form button that renders the label configured for `slot` against the target
// items and sends it to a Label Printer chosen at click time.
//
//   frm           - the form the button is added to (required)
//   label         - button text, also used as the dialog title (required)
//   slot          - Bullwheel Settings ▸ Printing ▸ Labels slot, e.g. 'swap_tag' (required)
//   doctype       - default doctype for items that carry none; a value, or a callback
//                   returning one (or a promise for one). Defaults to the form's own
//                   DocType.
//   items         - the items to print, in any shape the items contract above allows.
//                   Defaults to the form's own document.
//   group         - custom button group. Defaults to 'Print Labels'.
//   empty_message - shown when a callback resolves no items, e.g. nothing selected.
//   method        - whitelisted server action to call. Defaults to
//                   'bullwheel.label_printing.print_labels'.
//
// A callback that resolves nothing is a normal outcome, not an error: the user is told
// via `empty_message` and nothing is printed.
bullwheel.printing.add_print_button = function ({
	frm,
	label,
	slot,
	doctype,
	items,
	group = DEFAULT_BUTTON_GROUP,
	empty_message,
	method = DEFAULT_PRINT_METHOD,
}) {
	frm.add_custom_button(
		__(label),
		async () => {
			const [target_doctype, target_items] = await Promise.all([
				resolve_value(doctype, frm, frm.doc.doctype),
				resolve_value(items, frm, frm.doc.name),
			]);

			const normalized_items = normalize_items(target_items);
			if (!normalized_items.length) {
				frappe.show_alert({
					message: empty_message || __('Select a document to print before printing {0}.', [__(label)]),
					indicator: 'orange',
				});
				return;
			}

			show_print_dialog({
				title: label,
				items: normalized_items,
				slot: slot,
				on_submit: (printer_name, printable_items) => {
					bullwheel.printing.send_print_request({
						method: method,
						printer_name: printer_name,
						slot: slot,
						doctype: target_doctype,
						items: printable_items,
						label: label,
					});
				},
			});
		},
		__(group)
	);
};

// Add a list-view bulk action that prints the label configured for `slot` for every
// checked row. Registered in the Actions menu, which Frappe only shows while rows are
// checked — call this from the list view's onload:
//
//   frappe.listview_settings['Ascend Product'] = {
//       onload(listview) {
//           bullwheel.printing.add_list_print_button({
//               listview, label: 'Print Ascend Tag', slot: 'ascend_tag',
//           });
//       },
//   };
//
//   listview      - the list view the action is added to (required)
//   label         - menu item text, also used as the dialog title (required)
//   slot          - Bullwheel Settings ▸ Printing ▸ Labels slot (required)
//   doctype       - default doctype for the checked items. Defaults to the list
//                   view's own DocType.
//   empty_message - shown when no rows are checked.
//   method        - whitelisted server action to call. Defaults to
//                   'bullwheel.label_printing.print_labels'.
bullwheel.printing.add_list_print_button = function ({
	listview,
	label,
	slot,
	doctype,
	empty_message,
	method = DEFAULT_PRINT_METHOD,
}) {
	listview.page.add_actions_menu_item(
		__(label),
		() => {
			const checked_names = listview.get_checked_items(true);
			const normalized_items = normalize_items(checked_names);
			if (!normalized_items.length) {
				frappe.show_alert({
					message: empty_message || __('Select at least one row to print {0}.', [__(label)]),
					indicator: 'orange',
				});
				return;
			}

			show_print_dialog({
				title: label,
				items: normalized_items,
				slot: slot,
				on_submit: (printer_name, printable_items) => {
					bullwheel.printing.send_print_request({
						method: method,
						printer_name: printer_name,
						slot: slot,
						doctype: doctype || listview.doctype,
						items: printable_items,
						label: label,
					});
				},
			});
		},
		false
	);
};
