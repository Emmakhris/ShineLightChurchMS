from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import AuditLog, ChurchSettings
from apps.members.models import Group, GroupMembership, LeadershipAssignment, Member, Position

from . import factories as f


class MemberModelTests(TestCase):
    def setUp(self):
        f.seed()

    def test_member_gets_an_id(self):
        m = f.member()
        m.refresh_from_db()
        self.assertEqual(m.member_no, f"SLC-{m.pk:05d}")

    def test_age_groups_follow_settings(self):
        today = date.today()
        child = f.member("Kofi", "A", "M", dob=today.replace(year=today.year - 8))
        youth = f.member("Esi", "B", "F", dob=today.replace(year=today.year - 20))
        adult = f.member("Yaw", "C", "M", dob=today.replace(year=today.year - 50))
        self.assertEqual(child.age_group, "Children")
        self.assertEqual(youth.age_group, "Youth")
        self.assertEqual(adult.age_group, "Adult")
        self.assertEqual(youth.fellowship, "Women")
        self.assertEqual(list(Member.objects.age_group("children")), [child])
        self.assertEqual(list(Member.objects.age_group("youth")), [youth])
        self.assertEqual(list(Member.objects.age_group("adults")), [adult])
        s = ChurchSettings.load()
        s.youth_max_age = 18
        s.save()
        self.assertEqual(Member.objects.age_group("youth").count(), 0)

    def test_consent_date_is_recorded(self):
        m = f.member(consent_given=True)
        self.assertEqual(m.consent_date, date.today())

    def test_changes_are_audited(self):
        m = f.member()
        m.phone = "0244000000"
        m.save()
        log = AuditLog.objects.filter(model="members.Member", object_id=str(m.pk))
        self.assertTrue(log.filter(action="create").exists())
        self.assertEqual(log.get(action="update").changes["phone"], ["", "0244000000"])

    def test_current_leadership(self):
        m = f.member()
        pos = Position.objects.get(name="Elder")
        LeadershipAssignment.objects.create(member=m, position=pos, start_date=date(2020, 1, 1), end_date=date(2021, 1, 1))
        current = LeadershipAssignment.objects.create(member=m, position=pos, start_date=date(2024, 1, 1))
        self.assertEqual(list(LeadershipAssignment.objects.current()), [current])


class MemberViewTests(TestCase):
    def setUp(self):
        f.seed()

    def test_admin_can_add_member_with_groups(self):
        admin = f.user("sec", "Church administrator")
        self.client.force_login(admin)
        youth = Group.objects.get(name="Youth Ministry")
        resp = self.client.post(reverse("members:member_add"), {
            "first_name": "Kwame", "last_name": "Boateng", "gender": "M", "status": "member",
            "groups": [youth.pk], "consent_given": "on", "sms_opt_in": "on",
        })
        self.assertEqual(resp.status_code, 302)
        m = Member.objects.get(last_name="Boateng")
        self.assertEqual(list(m.church_groups.all()), [youth])
        self.assertEqual(m.created_by, admin)

    def test_usher_cannot_add_members(self):
        self.client.force_login(f.user("usher", "Usher"))
        self.assertEqual(self.client.get(reverse("members:member_add")).status_code, 403)

    def test_anonymous_redirected_to_login(self):
        resp = self.client.get(reverse("members:member_list"))
        self.assertRedirects(resp, f"{reverse('login')}?next={reverse('members:member_list')}")

    def test_group_leader_sees_only_their_group(self):
        youth = Group.objects.get(name="Youth Ministry")
        choir = Group.objects.get(name="Choir")
        leader_member = f.member("Leader", "One")
        in_youth = f.member("Youth", "Person")
        in_choir = f.member("Choir", "Person")
        GroupMembership.objects.create(member=in_youth, group=youth)
        GroupMembership.objects.create(member=in_choir, group=choir)
        LeadershipAssignment.objects.create(
            member=leader_member, position=Position.objects.get(name="President"), group=youth
        )
        self.client.force_login(f.user("leader", "Group leader", member=leader_member))
        resp = self.client.get(reverse("members:member_list"))
        self.assertContains(resp, "Youth Person")
        self.assertNotContains(resp, "Choir Person")
        self.assertEqual(self.client.get(reverse("members:member_detail", args=[in_choir.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("members:group_detail", args=[choir.pk])).status_code, 404)

    def test_export_excel(self):
        f.member()
        self.client.force_login(f.user("sec", "Church administrator"))
        resp = self.client.get(reverse("members:member_export"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("spreadsheetml", resp["Content-Type"])
