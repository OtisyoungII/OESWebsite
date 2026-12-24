"""Owner-only Visitor Intelligence tab in the existing local OES Core UI."""
from datetime import date, datetime, timezone
import tkinter as tk
from tkinter import ttk

from .visitor_report import PRODUCT_EVENTS, RANGES, visitor_report


class VisitorCenter(ttk.Frame):
    def __init__(self, parent, store):
        super().__init__(parent)
        self.store = store
        controls = ttk.Frame(self)
        controls.pack(fill='x', padx=12, pady=10)
        self.selection = tk.StringVar(value='7 days')
        ttk.Combobox(controls, values=RANGES, textvariable=self.selection,
                     state='readonly', width=17).pack(side='left')
        today = datetime.now(timezone.utc).date().isoformat()
        self.dates = [tk.StringVar(value=today), tk.StringVar(value=today)]
        for label, value in zip(('From UTC', 'Through UTC'), self.dates):
            ttk.Label(controls, text=label).pack(side='left', padx=(8, 2))
            ttk.Entry(controls, textvariable=value, width=12).pack(side='left')
        ttk.Button(controls, text='Apply', command=self.refresh).pack(side='left', padx=6)
        self.summary = ttk.Label(self, wraplength=690)
        self.summary.pack(fill='x', padx=12)
        self.chart = tk.Canvas(self, height=115, bg='#142131', highlightthickness=0)
        self.chart.pack(fill='x', padx=12, pady=8)
        self.days = []
        self.chart.bind('<Configure>', lambda _: self.draw(self.days))
        self.tree = ttk.Treeview(self, columns=('value',), height=9)
        self.tree.heading('#0', text='Metric')
        self.tree.heading('value', text='Recorded')
        self.tree.column('value', width=210)
        scroll = ttk.Scrollbar(self, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True, padx=12, pady=(0, 5))
        self.refresh()

    def refresh(self):
        if not self.store:
            self.summary.configure(text='Local telemetry is unavailable.')
            return
        try:
            data = visitor_report(self.store, self.selection.get(), *(v.get() for v in self.dates))
        except (ValueError, OverflowError, KeyError):
            self.summary.configure(text='Use valid UTC dates in YYYY-MM-DD order.')
            return
        except Exception:
            self.summary.configure(text='Telemetry could not be read. Try again.')
            return

        self.tree.delete(*self.tree.get_children())
        counts = data['totals']
        metric = lambda key: counts.get(key, 0)
        coverage = data['coverage_start']
        detail = (datetime.fromtimestamp(coverage, timezone.utc).strftime('%Y-%m-%d UTC')
                  if coverage else 'no retained events')
        self.summary.configure(text=f'{metric("website_session_started"):,} recorded website session starts · '
                               f'{metric("eyeball_opened"):,} chat opens · '
                               f'{metric("response_completed"):,} completed responses\n'
                               f'Detailed coverage begins {detail}. Partial days and request joins '
                               'use retained events and may undercount.')
        def group(label, rows):
            parent = self.tree.insert('', 'end', text=label, open=True)
            for key, value in rows:
                self.tree.insert(parent, 'end', text=key, values=(value,))
        group('Visitor acquisition', [('Website starts (session events, not people)',
              metric('website_session_started')), ('Unique / returning / referrals', 'Not collected')])
        group('Eyeball engagement', [(label, metric(key)) for label, key in [
              ('Chat opens (not distinct conversations)', 'eyeball_opened'),
              ('Browser message submissions', 'eyeball_message_submitted'),
              ('Accepted backend requests', 'request_accepted')]])
        group('Request outcomes (retained accepted IDs)', sorted(data['outcomes'].items()))
        group('Product interest', [(key.replace('_', ' ').capitalize(), value)
              for key, value in sorted(counts.items())
              if any(key.startswith(event + ':product_target:') for event in PRODUCT_EVENTS)])
        group('Affiliate referral link clicks', [
              (key.rsplit(':', 1)[-1], value) for key, value in sorted(counts.items())
              if key.startswith('affiliate_link_activated:affiliate_target:')])
        latency = data['latency']
        group('Reliability and model usage', [
              ('Completed response events', metric('response_completed')), ('Safe-error events', metric('safe_error')),
              ('Inference attempts', metric('inference_attempted')), ('Corrections', metric('correction_attempted')),
              ('Mean / p50 / p95 (ms)', ' / '.join(str(latency[k]) if latency[k] is not None else '—'
                 for k in ('mean_ms', 'p50_ms', 'p95_ms'))), ('Retained percentile samples', latency['samples'])])
        group('Business opportunities (existing operational classifications)', [
              (key.rsplit(':', 1)[-1].replace('_', ' ').capitalize(), value)
              for key, value in sorted(counts.items())
              if key.startswith('situation_classified:interaction_kind:')])
        group('Network activity and business leads', [('Visitor network, business intent and leads', 'Collection disabled')])
        group('Infrastructure', [('AWS costs and model tokens', 'No verified feed')])
        self.days = data['days']
        self.draw(self.days)

    def copy_report(self):
        lines = [self.summary.cget('text')]
        for parent in self.tree.get_children():
            lines.append(self.tree.item(parent, 'text'))
            for row in self.tree.get_children(parent):
                lines.append(f"{self.tree.item(row, 'text')}: {self.tree.item(row, 'values')[0]}")
        self.clipboard_clear()
        self.clipboard_append('\n'.join(lines))


    def draw(self, days):
        self.chart.delete('all')
        self.chart.create_text(12, 12, anchor='nw', fill='#d0e2f3',
                               text='Website session starts · latest 30 UTC days with data. Gaps are unobserved')
        if not days:
            return
        width = max(300, self.chart.winfo_width(), self.winfo_width())
        last_day = date.fromisoformat(days[-1][0])
        days = [(day, count, (last_day - date.fromisoformat(day)).days)
                for day, count in days if (last_day - date.fromisoformat(day)).days < 30]
        span = days[0][2] + 1
        stride = (width - 48) / span
        peak = max(value for _, value, _ in days)
        for index, (day, count, days_ago) in enumerate(days):
            x = 14 + stride * (span - 1 - days_ago)
            self.chart.create_rectangle(x, 88 - 55 * count / max(1, peak),
                                        x + stride * .74, 88, fill='#64c3a1', outline='')
            if index in (0, len(days) - 1):
                self.chart.create_text(x, 98, text=day[5:], fill='#d0e2f3', anchor='nw')
