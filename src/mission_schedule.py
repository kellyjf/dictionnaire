"""Public details of one occurrence of a published edition."""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

PENDING_LOCATION = 'À confirmer'


@dataclass(frozen=True)
class Schedule:
    starts_at: int
    minutes: int
    location: str
    zone: str

    @classmethod
    def from_local(cls, local, minutes, location, zone):
        location = ' '.join(location.split()) or PENDING_LOCATION
        if not 1<=minutes<=1440:
            raise ValueError('Choose a duration.')
        tz = ZoneInfo(zone)
        value = int(local.replace(tzinfo=tz).timestamp())
        if datetime.fromtimestamp(value,tz).replace(tzinfo=None)!=local:
            raise ValueError('Choose an existing local time.')
        return cls(value,minutes,location,zone)

    @property
    def stamp(self):
        return datetime.fromtimestamp(self.starts_at,ZoneInfo(self.zone)).strftime('%Y-%m-%d  %H:%M %Z')

    @property
    def pending(self):
        return self.location==PENDING_LOCATION

    def place(self,english):
        return 'To be confirmed' if self.pending and english else self.location

    def label(self,english):
        return f'{self.stamp}  ·  {self.minutes} min  ·  {self.place(english)}'


def schedules(db,rid):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='lm_meeting_details'").fetchone():
        return {}
    return {mid:Schedule(*values) for mid,*values in db.execute('''
        SELECT m.id,m.starts_at,d.minutes,d.location,d.zone FROM lm_meeting m
        JOIN lm_meeting_details d ON m.id=d.meeting_id WHERE m.revision_id=?
        ORDER BY m.state='closed',m.rowid DESC''',(rid,))}


def reschedule(book,rid,mid,previous,details):
    from mission_lessons import Conflict
    with book.db as db:
        db.execute('BEGIN IMMEDIATE')
        if schedules(db,rid).get(mid)!=previous:
            raise Conflict()
        if db.execute("""UPDATE lm_meeting SET starts_at=? WHERE id=? AND revision_id=? AND state='scheduled'""",
                      (details.starts_at,mid,rid)).rowcount!=1:
            raise Conflict()
        db.execute('UPDATE lm_meeting_details SET minutes=?,location=?,zone=? WHERE meeting_id=?',
                   (details.minutes,details.location,details.zone,mid))
