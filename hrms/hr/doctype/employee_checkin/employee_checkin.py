# Copyright (c) 2019, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt


from datetime import date, datetime, timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, get_datetime, now_datetime

from hrms.hr.doctype.shift_assignment.shift_assignment import get_actual_start_end_datetime_of_shift
from hrms.hr.utils import (
	get_distance_between_coordinates,
	set_geolocation_from_coordinates,
	validate_active_employee,
)

SELFIE_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
SELFIE_MAX_SIDE = 960


class CheckinRadiusExceededError(frappe.ValidationError):
	pass


class SelfieRequiredError(frappe.ValidationError):
	pass


class EmployeeCheckin(Document):
	def before_validate(self):
		self.time = get_datetime(self.time).replace(microsecond=0)

	def validate(self):
		validate_active_employee(self.employee)
		self.validate_selfie()
		self.validate_duplicate_log()
		self.validate_time_change()
		self.fetch_shift()
		self.set_geolocation()
		self.validate_distance_from_shift_location()

	def after_insert(self):
		# the day's first check-in outside the office asks the employee's supervisors (Drea)
		from hrms.hr.doctype.attendance_request.outside_office import create_for_checkin

		create_for_checkin(self)

	def on_trash(self):
		# a wrong check-in is deleted by HR so the employee can check in again (Drea, 1 Dec 2026)
		from hrms.hr.attendance_correction import delete_outside_office_request

		delete_outside_office_request(self)

	def validate_selfie(self):
		# employees checking themselves in must go through add_log_with_selfie; Automatic Check-in
		# (hrms.hr.auto_checkin, server side only) has no camera
		if not self.is_new() or self.flags.selfie_checkin or self.flags.auto_checkin:
			return

		if is_selfie_required_for(self.employee):
			frappe.throw(
				_("Please check in with a live selfie from the app."),
				title=_("Selfie Required"),
				exc=SelfieRequiredError,
			)

	def validate_duplicate_log(self):
		doc = frappe.db.exists(
			"Employee Checkin",
			{
				"employee": self.employee,
				"time": self.time,
				"name": ("!=", self.name),
				"log_type": self.log_type,
			},
		)
		if doc:
			doc_link = frappe.get_desk_link("Employee Checkin", doc)
			frappe.throw(
				_("This employee already has a log with the same timestamp.{0}").format("<Br>" + doc_link)
			)

	def validate_time_change(self):
		if self.attendance and self.has_value_changed("time"):
			frappe.throw(
				title=_("Cannot Modify Time"),
				msg=_(
					"An attendance record is linked to this checkin. Please cancel the attendance before modifying time."
				),
			)

	@frappe.whitelist()
	def set_geolocation(self):
		set_geolocation_from_coordinates(self)

	@frappe.whitelist()
	def fetch_shift(self):
		if not (
			shift_actual_timings := get_actual_start_end_datetime_of_shift(
				self.employee, get_datetime(self.time), True
			)
		):
			self.shift = None
			self.offshift = 1
			return

		if (
			shift_actual_timings.shift_type.determine_check_in_and_check_out
			== "Strictly based on Log Type in Employee Checkin"
			and not self.log_type
			and not self.skip_auto_attendance
		):
			frappe.throw(
				_("Log Type is required for check-ins falling in the shift: {0}.").format(
					shift_actual_timings.shift_type.name
				)
			)
		if not self.attendance:
			self.offshift = 0
			self.shift = shift_actual_timings.shift_type.name
			self.shift_actual_start = shift_actual_timings.actual_start
			self.shift_actual_end = shift_actual_timings.actual_end
			self.shift_start = shift_actual_timings.start_datetime
			self.shift_end = shift_actual_timings.end_datetime
			self.overtime_type = shift_actual_timings.overtime_type or None

	def validate_distance_from_shift_location(self):
		"""Outside the office's check-in radius the employee can still check in, with a reason
		(Meeting di Luar / Tugas di Luar / WFH) and an optional note; their supervisors decide on it that
		day (hrms.hr.doctype.attendance_request.outside_office)."""
		if not frappe.db.get_single_value("HR Settings", "allow_geolocation_tracking"):
			return

		# Automatic Check-in on a shift without an office (working from home) has no location
		if self.flags.auto_checkin and not (self.latitude or self.longitude):
			return

		if not (self.latitude or self.longitude):
			frappe.throw(_("Latitude and longitude values are required for checking in."))

		if not self.is_new():
			return

		from hrms.hr.doctype.attendance_request.outside_office import clean_note
		from hrms.hr.office_range import OUTSIDE_OFFICE_REASONS, get_checkin_location

		self.office_distance = None
		self.outside_office_range = 0
		location = get_checkin_location(self.employee, self.shift, self.time)
		if not location:
			self.outside_office_reason = self.outside_office_note = None
			return

		distance = get_distance_between_coordinates(
			location.latitude, location.longitude, self.latitude, self.longitude
		)
		self.office_distance = round(distance)
		if distance <= location.radius:
			self.outside_office_reason = self.outside_office_note = None
			return

		self.outside_office_range = 1
		self.outside_office_note = clean_note(self.outside_office_note)
		if self.outside_office_reason not in OUTSIDE_OFFICE_REASONS:
			frappe.throw(
				_(
					"You are {0} m from {1}; check-in there is within {2} m. Choose why you are checking in from here: {3}."
				).format(
					self.office_distance,
					location.name,
					location.radius,
					_(" or ").join(OUTSIDE_OFFICE_REASONS),
				),
				title=_("Outside the Office"),
				exc=CheckinRadiusExceededError,
			)


@frappe.whitelist(methods=["POST"])
def add_log_based_on_employee_field(
	employee_field_value: str | int,
	timestamp: str | datetime,
	device_id: str | int | None = None,
	log_type: str | None = None,
	skip_auto_attendance: str | bool | int = 0,
	employee_fieldname: str = "attendance_device_id",
	latitude: str | float | None = None,
	longitude: str | float | None = None,
) -> Document:
	"""Finds the relevant Employee using the employee field value and creates a Employee Checkin.

	:param employee_field_value: The value to look for in employee field.
	:param timestamp: The timestamp of the Log. Currently expected in the following format as string: '2019-05-08 10:48:08.000000'
	:param device_id: (optional)Location / Device ID. A short string is expected.
	:param log_type: (optional)Direction of the Punch if available (IN/OUT).
	:param skip_auto_attendance: (optional)Skip auto attendance field will be set for this log(0/1).
	:param employee_fieldname: (Default: attendance_device_id)Name of the field in Employee DocType based on which employee lookup will happen.
	:latitude: (optional) Latitude of the shift location.
	:longitude: (optional) Longitude of the shift location.
	"""

	if not employee_field_value or not timestamp:
		frappe.throw(_("'employee_field_value' and 'timestamp' are required."))

	allowed_employee_fieldnames = {"name", "employee", "attendance_device_id"}
	if employee_fieldname not in allowed_employee_fieldnames:
		frappe.throw(
			_("'employee_fieldname' must be one of {0}.").format(", ".join(allowed_employee_fieldnames))
		)

	employee = frappe.db.get_values(
		"Employee",
		{employee_fieldname: employee_field_value},
		["name", "employee_name", employee_fieldname],
		as_dict=True,
	)
	if employee:
		employee = employee[0]
	else:
		frappe.throw(
			_("No Employee found for the given employee field value. '{}': {}").format(
				employee_fieldname, employee_field_value
			)
		)

	doc = frappe.new_doc("Employee Checkin")
	doc.employee = employee.name
	doc.employee_name = employee.employee_name
	doc.time = timestamp
	doc.device_id = device_id
	doc.log_type = log_type
	doc.latitude = latitude
	doc.longitude = longitude
	if cint(skip_auto_attendance) == 1:
		doc.skip_auto_attendance = "1"
	doc.insert()

	return doc


@frappe.whitelist(methods=["POST"])
def add_log_with_selfie(
	log_type: str,
	selfie: str,
	latitude: str | float | None = None,
	longitude: str | float | None = None,
	device_id: str | None = None,
	outside_office_reason: str | None = None,
	outside_office_note: str | None = None,
) -> Document:
	"""Creates an Employee Checkin for the logged-in employee with a camera selfie attached.

	The time is the server's. The photo is re-encoded (resized, orientation applied, metadata removed)
	and stored as a private file on the checkin.

	:param log_type: Direction of the punch (IN/OUT).
	:param selfie: The photo as a base64 data URL (`data:image/jpeg;base64,...`) or plain base64.
	:param latitude: (optional) Latitude of the employee.
	:param longitude: (optional) Longitude of the employee.
	:param device_id: (optional) Location / Device ID.
	:param outside_office_reason: (optional) Why the employee checks in outside the office's radius.
	:param outside_office_note: (optional) The employee's own words on it, e.g. which client.
	"""
	if not frappe.db.get_single_value("HR Settings", "allow_employee_checkin_from_mobile_app"):
		frappe.throw(_("Checking in from the mobile app is disabled in HR Settings."))

	if log_type not in ("IN", "OUT"):
		frappe.throw(_("Log Type must be IN or OUT."))

	employee = frappe.db.get_value(
		"Employee",
		{"user_id": frappe.session.user, "status": "Active"},
		["name", "employee_name"],
		as_dict=True,
	)
	if not employee:
		frappe.throw(_("Your login is not linked to an active employee."), frappe.PermissionError)

	content = compress_selfie(selfie)

	doc = frappe.new_doc("Employee Checkin")
	doc.employee = employee.name
	doc.employee_name = employee.employee_name
	doc.log_type = log_type
	doc.time = now_datetime()
	doc.device_id = device_id
	doc.latitude = latitude
	doc.longitude = longitude
	doc.outside_office_reason = outside_office_reason
	doc.outside_office_note = outside_office_note
	doc.flags.selfie_checkin = True
	# the employee is the session user's own; time and selfie are above the Employee role's permlevel
	doc.insert(ignore_permissions=True)

	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}-selfie.jpg",
			"content": content,
			"is_private": 1,
			"attached_to_doctype": "Employee Checkin",
			"attached_to_name": doc.name,
			"attached_to_field": "selfie",
		}
	).insert(ignore_permissions=True)
	doc.db_set("selfie", file.file_url)

	return doc


def compress_selfie(selfie: str) -> bytes:
	"""Decodes the photo, checks it is an image and returns it as a small JPEG without metadata."""
	import base64
	import binascii
	import io

	from PIL import Image, ImageOps, UnidentifiedImageError

	if not selfie:
		frappe.throw(_("A selfie is required to check in."), exc=SelfieRequiredError)

	if selfie.startswith("data:"):
		selfie = selfie.split(",", 1)[-1]

	try:
		content = base64.b64decode(selfie, validate=True)
	except (binascii.Error, ValueError):
		frappe.throw(_("The selfie could not be read. Please take it again."))

	if len(content) > SELFIE_MAX_UPLOAD_BYTES:
		frappe.throw(_("The selfie is too large. Please take it again."))

	try:
		with Image.open(io.BytesIO(content)) as image:
			image = ImageOps.exif_transpose(image).convert("RGB")
			image.thumbnail((SELFIE_MAX_SIDE, SELFIE_MAX_SIDE))
			output = io.BytesIO()
			image.save(output, format="JPEG", quality=80, optimize=True)
	except (UnidentifiedImageError, Image.DecompressionBombError, OSError):
		frappe.throw(_("The selfie is not a valid image. Please take it again."))

	return output.getvalue()


def is_selfie_required_for(employee: str, user: str | None = None) -> bool:
	"""Whether the user is the employee themselves and HR Settings require a live selfie."""
	if not frappe.db.get_single_value("HR Settings", "require_selfie_for_checkin"):
		return False

	return frappe.db.get_value("Employee", employee, "user_id") == (user or frappe.session.user)


def has_permission(doc, ptype=None, user=None, debug=False) -> bool:
	# with live selfies required, employees can't edit, re-attach or delete their own checkins; HR can
	if ptype not in ("write", "delete"):
		return True

	return not is_selfie_required_for(doc.employee, user)


def delete_expired_selfies() -> None:
	"""Deletes check-in selfies older than HR Settings' "Delete Selfies After (Days)" (90, the owner's
	decision of 7 Dec 2026) with their links, and clears the old HRIS's photo links on the same rule."""
	retention_days = cint(frappe.db.get_single_value("HR Settings", "selfie_retention_days"))
	if retention_days <= 0:
		return

	cutoff = add_days(now_datetime(), -retention_days)
	files = frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": "Employee Checkin",
			"attached_to_field": "selfie",
			"creation": ("<", cutoff),
		},
		fields=["name", "attached_to_name"],
	)
	for file in files:
		frappe.db.set_value("Employee Checkin", file.attached_to_name, "selfie", None, update_modified=False)
		frappe.delete_doc("File", file.name, ignore_permissions=True)

	EmployeeCheckin = frappe.qb.DocType("Employee Checkin")
	(
		frappe.qb.update(EmployeeCheckin)
		.set(EmployeeCheckin.old_hris_photo_link, None)
		.where(EmployeeCheckin.old_hris_photo_link.isnotnull() & (EmployeeCheckin.time < cutoff))
	).run()


@frappe.whitelist(methods=["POST"])
def bulk_fetch_shift(checkins: list[str] | str) -> None:
	if isinstance(checkins, str):
		checkins = frappe.json.loads(checkins)
	for d in checkins:
		doc = frappe.get_doc("Employee Checkin", d)
		doc.fetch_shift()
		doc.flags.ignore_validate = True
		doc.save()


def mark_attendance_and_link_log(
	logs: list[Document],
	attendance_status: str,
	attendance_date: str | date,
	working_hours: float | None = None,
	late_entry: int | bool = False,
	early_exit: int | bool = False,
	in_time: datetime | None = None,
	out_time: datetime | None = None,
	shift: str | None = None,
	overtime_type: str | None = None,
) -> Document | None:
	"""Creates an attendance and links the attendance to the Employee Checkin.
	Note: If attendance is already present for the given date, the logs are marked as skipped and no exception is thrown.

	:param logs: The List of 'Employee Checkin'.
	:param attendance_status: Attendance status to be marked. One of: (Present, Absent, Half Day, Skip). Note: 'On Leave' is not supported by this function.
	:param attendance_date: Date of the attendance to be created.
	:param working_hours: (optional)Number of working hours for the given date.
	"""
	log_names = [x.name for x in logs]
	employee = logs[0].employee

	if attendance_status == "Skip":
		skip_attendance_in_checkins(log_names)
		return None

	if attendance_status not in ("Present", "Absent", "Half Day"):
		frappe.throw(_("{0} is an invalid Attendance Status.").format(attendance_status))

	try:
		frappe.db.savepoint("attendance_creation")

		attendance = create_or_update_attendance(
			employee=employee,
			attendance_date=attendance_date,
			attendance_status=attendance_status,
			working_hours=working_hours,
			shift=shift,
			late_entry=late_entry,
			early_exit=early_exit,
			in_time=in_time,
			out_time=out_time,
			overtime_type=overtime_type,
		)

		if attendance_status == "Absent":
			attendance.add_comment(
				text=_("Employee was marked Absent for not meeting the working hours threshold.")
			)

		update_attendance_in_checkins(log_names, attendance.name)
		return attendance

	except frappe.ValidationError as e:
		handle_attendance_exception(log_names, e)
		return None


def create_or_update_attendance(
	employee,
	attendance_date,
	attendance_status,
	working_hours=None,
	shift=None,
	late_entry=False,
	early_exit=False,
	in_time=None,
	out_time=None,
	overtime_type=None,
):
	"""Creates a new attendance or updates an existing half-day attendance."""
	if attendance := get_existing_half_day_attendance(employee, attendance_date):
		frappe.db.set_value(
			"Attendance",
			attendance.name,
			{
				"working_hours": working_hours,
				"shift": shift,
				"late_entry": late_entry,
				"early_exit": early_exit,
				"in_time": in_time,
				"out_time": out_time,
				"half_day_status": "Absent" if attendance_status == "Absent" else "Present",
				"modify_half_day_status": 0,
			},
		)
		return frappe.get_doc("Attendance", attendance.name)
	else:
		attendance = frappe.new_doc("Attendance")
		attendance.update(
			{
				"doctype": "Attendance",
				"employee": employee,
				"attendance_date": attendance_date,
				"status": attendance_status,
				"working_hours": working_hours,
				"shift": shift,
				"late_entry": late_entry,
				"early_exit": early_exit,
				"in_time": in_time,
				"out_time": out_time,
			}
		)

		# Set overtime data if applicable
		if overtime_type and attendance_status == "Present":
			overtime_data = get_overtime_data(shift, working_hours)
			if overtime_data:
				attendance.update(
					{
						"overtime_type": overtime_type,
						"standard_working_hours": overtime_data.get("standard_working_hours"),
						"actual_overtime_duration": overtime_data.get("actual_overtime_duration"),
					}
				)
		attendance.save()
		attendance.submit()

	return attendance


def get_overtime_data(shift_name, working_hours):
	overtime_data = {}

	shift_type_details = frappe.db.get_value(
		doctype="Shift Type",
		filters={"name": shift_name},
		fieldname=["allow_overtime", "start_time", "end_time"],
		as_dict=True,
	)

	if not shift_type_details or not shift_type_details.allow_overtime:
		return overtime_data

	standard_working_hours = calculate_time_difference(
		shift_type_details.start_time, shift_type_details.end_time
	)

	if working_hours > standard_working_hours:
		actual_overtime_duration = working_hours - standard_working_hours
		overtime_data = {
			"standard_working_hours": standard_working_hours,
			"actual_overtime_duration": actual_overtime_duration,
		}

	return overtime_data


def get_existing_half_day_attendance(employee, attendance_date):
	attendance_name = frappe.db.exists(
		"Attendance",
		{
			"employee": employee,
			"attendance_date": attendance_date,
			"status": "Half Day",
			"modify_half_day_status": 1,
			"leave_type": ("is", "set"),
		},
	)

	if attendance_name:
		attendance_doc = frappe.get_doc("Attendance", attendance_name)
		return attendance_doc
	return None


def calculate_working_hours(logs, check_in_out_type, working_hours_calc_type):
	"""Given a set of logs in chronological order calculates the total working hours based on the parameters.
	Zero is returned for all invalid cases.

	:param logs: The List of 'Employee Checkin'.
	:param check_in_out_type: One of: 'Alternating entries as IN and OUT during the same shift', 'Strictly based on Log Type in Employee Checkin'
	:param working_hours_calc_type: One of: 'First Check-in and Last Check-out', 'Every Valid Check-in and Check-out'
	"""
	total_hours = 0
	in_time = out_time = None
	if check_in_out_type == "Alternating entries as IN and OUT during the same shift":
		in_time = logs[0].time
		if len(logs) >= 2:
			out_time = logs[-1].time
		if working_hours_calc_type == "First Check-in and Last Check-out":
			# assumption in this case: First log always taken as IN, Last log always taken as OUT
			total_hours = time_diff_in_hours(in_time, logs[-1].time)
		elif working_hours_calc_type == "Every Valid Check-in and Check-out":
			logs = logs[:]
			while len(logs) >= 2:
				total_hours += time_diff_in_hours(logs[0].time, logs[1].time)
				del logs[:2]

	elif check_in_out_type == "Strictly based on Log Type in Employee Checkin":
		if working_hours_calc_type == "First Check-in and Last Check-out":
			first_in_log_index = find_index_in_dict(logs, "log_type", "IN")
			first_in_log = logs[first_in_log_index] if first_in_log_index or first_in_log_index == 0 else None
			last_out_log_index = find_index_in_dict(reversed(logs), "log_type", "OUT")
			last_out_log = (
				logs[len(logs) - 1 - last_out_log_index]
				if last_out_log_index or last_out_log_index == 0
				else None
			)
			in_time = getattr(first_in_log, "time", None)
			out_time = getattr(last_out_log, "time", None)
			if first_in_log and last_out_log:
				total_hours = time_diff_in_hours(in_time, out_time)
		elif working_hours_calc_type == "Every Valid Check-in and Check-out":
			in_log = out_log = None
			for log in logs:
				if in_log and out_log:
					if not in_time:
						in_time = in_log.time
					out_time = out_log.time
					total_hours += time_diff_in_hours(in_log.time, out_log.time)
					in_log = out_log = None
				if not in_log:
					in_log = log if log.log_type == "IN" else None
					if in_log and not in_time:
						in_time = in_log.time
				elif not out_log:
					out_log = log if log.log_type == "OUT" else None

			if in_log and out_log:
				out_time = out_log.time
				total_hours += time_diff_in_hours(in_log.time, out_log.time)

	return total_hours, in_time, out_time


def time_diff_in_hours(start, end):
	return round(float((end - start).total_seconds()) / 3600, 2)


def find_index_in_dict(dict_list, key, value):
	return next((index for (index, d) in enumerate(dict_list) if d[key] == value), None)


def handle_attendance_exception(log_names: list, error_message: str):
	frappe.db.rollback(save_point="attendance_creation")
	frappe.clear_messages()
	skip_attendance_in_checkins(log_names)
	add_comment_in_checkins(log_names, error_message)


def add_comment_in_checkins(log_names: list, error_message: str):
	text = "{prefix}<br>{error_message}".format(
		prefix=frappe.bold(_("Reason for skipping auto attendance:")), error_message=error_message
	)

	for name in log_names:
		frappe.get_doc(
			{
				"doctype": "Comment",
				"comment_type": "Comment",
				"reference_doctype": "Employee Checkin",
				"reference_name": name,
				"content": text,
			}
		).insert(ignore_permissions=True)


def skip_attendance_in_checkins(log_names: list):
	EmployeeCheckin = frappe.qb.DocType("Employee Checkin")
	(
		frappe.qb.update(EmployeeCheckin)
		.set("skip_auto_attendance", 1)
		.where(EmployeeCheckin.name.isin(log_names))
	).run()


def update_attendance_in_checkins(log_names: list, attendance_id: str):
	EmployeeCheckin = frappe.qb.DocType("Employee Checkin")
	(
		frappe.qb.update(EmployeeCheckin)
		.set("attendance", attendance_id)
		.where(EmployeeCheckin.name.isin(log_names))
	).run()


def calculate_time_difference(start_time, end_time):
	if end_time < start_time:
		end_time += timedelta(days=1)
	time_difference = abs(start_time - end_time)

	return round(time_difference.total_seconds() / 3600, 2)
