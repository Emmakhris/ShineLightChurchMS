from django.test import TestCase
from django.urls import reverse

from apps.attendance.models import AttendanceRecord, HeadCount, Meeting
from apps.members.models import Group, GroupMembership

from . import factories as f


class AttendanceTests(TestCase):
    def setUp(self):
        f.seed()
        self.usher = f.user("usher", "Usher")
        self.admin = f.user("sec", "Church administrator")

    def test_headcount_saved(self):
        meeting = Meeting.objects.create(title="First Service")
        self.client.force_login(self.usher)
        self.client.post(reverse("attendance:headcount_save", args=[meeting.pk]),
                         {"men": 40, "women": 55, "children": 30, "visitors": 5})
        self.assertEqual(HeadCount.objects.get(meeting=meeting).total, 125)
        self.assertEqual(meeting.total_attendance, 125)

    def test_visitors_cannot_exceed_total(self):
        meeting = Meeting.objects.create(title="First Service")
        self.client.force_login(self.usher)
        self.client.post(reverse("attendance:headcount_save", args=[meeting.pk]),
                         {"men": 1, "women": 1, "children": 0, "visitors": 5})
        self.assertFalse(HeadCount.objects.exists())

    def test_marking_attendance_for_a_group(self):
        group = Group.objects.get(name="Choir")
        a, b = f.member("A", "One"), f.member("B", "Two")
        outsider = f.member("C", "Three")
        for m in (a, b):
            GroupMembership.objects.create(member=m, group=group)
        meeting = Meeting.objects.create(title="Choir rehearsal", meeting_type="group", group=group)
        self.client.force_login(self.admin)
        url = reverse("attendance:mark", args=[meeting.pk])
        self.client.post(url, {"present": [a.pk, outsider.pk]})
        self.assertEqual(list(meeting.records.filter(present=True).values_list("member_id", flat=True)), [a.pk])
        # Unticking marks absent; ticking another marks present.
        self.client.post(url, {"present": [b.pk]})
        self.assertFalse(AttendanceRecord.objects.get(meeting=meeting, member=a).present)
        self.assertTrue(AttendanceRecord.objects.get(meeting=meeting, member=b).present)

    def test_report_and_pages_render(self):
        m = Meeting.objects.create(title="First Service")
        HeadCount.objects.create(meeting=m, men=10, women=12, children=3)
        self.client.force_login(self.admin)
        for name, args in [("attendance:meeting_list", []), ("attendance:meeting_detail", [m.pk]),
                           ("attendance:report", []), ("attendance:visitor_list", [])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)
