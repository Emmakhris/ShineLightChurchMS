from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.attendance.models import FollowUpNote, Visitor
from apps.members.models import Member

from . import factories as f


class FollowUpTests(TestCase):
    def setUp(self):
        f.seed()
        self.v = Visitor.objects.create(name="Mary Adjei Mensah", phone="0201234567", gender="F")

    def test_note_updates_status_and_assigns(self):
        user = f.user("fu", "Follow-up team")
        self.client.force_login(user)
        self.client.post(reverse("attendance:visitor_note", args=[self.v.pk]), {
            "method": "call", "note": "Will come on Sunday", "follow_up_status": "contacted", "next_contact_date": date.today(),
        })
        self.v.refresh_from_db()
        self.assertEqual(self.v.follow_up_status, "contacted")
        self.assertEqual(self.v.assigned_to, user)
        self.assertEqual(FollowUpNote.objects.get().created_by, user)

    def test_convert_to_member(self):
        self.client.force_login(f.user("sec", "Church administrator"))
        self.client.post(reverse("attendance:visitor_convert", args=[self.v.pk]))
        m = Member.objects.get()
        self.assertEqual((m.first_name, m.last_name, m.status), ("Mary", "Adjei Mensah", "new_convert"))
        self.v.refresh_from_db()
        self.assertEqual(self.v.became_member, m)
        self.assertEqual(self.v.follow_up_status, "joined")
