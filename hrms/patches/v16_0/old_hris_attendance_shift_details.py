from hrms.hr.doctype.old_hris_import.shift_details import fill_imported_attendance


def execute():
	"""Days imported from the old HRIS get the WFH shift, In/Out Time and working hours (Drea, 1 Dec 2026)."""
	fill_imported_attendance()
