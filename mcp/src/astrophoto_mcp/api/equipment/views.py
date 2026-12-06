"""Agent-facing equipment projections."""

from .models import TECHNICAL_FIELDS


def device_view(item):
    result = {k: item.get(k) for k in ('equipment_type', 'name', 'product_name', 'notes', 'created_at_utc', 'updated_at_utc', *TECHNICAL_FIELDS)}
    result['archived'] = item.get('archived_at_utc') is not None
    if 'usage_summary' in item:
        result['equipment_groups'] = [x['name'] for x in item['usage_summary']]
    return result


def train_view(item):
    summary = item['summary']
    return {'name': item['name'], 'notes': item.get('notes'), 'camera': summary['camera'],
            'primary_optics': summary['primary_optics'],
            'accessory': next(iter(summary['accessories']), None),
            'filters': summary['filters'], 'other': summary['others'],
            'archived': item.get('archived_at_utc') is not None,
            'created_at_utc': item.get('created_at_utc'), 'updated_at_utc': item.get('updated_at_utc')}


def page_view(page, kind):
    view = device_view if kind == 'equipment' else train_view
    return {'items': [view(item) for item in page['items']], 'total': page['total'], 'next_cursor': page['next']}
