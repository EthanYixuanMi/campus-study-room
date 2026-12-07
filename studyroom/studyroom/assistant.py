import json
import os
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import Blueprint, current_app, jsonify, render_template, request, url_for
from sqlalchemy import select

from . import login_required, tr
from .models import Building
from .services import BookingError, RESOURCE_CATEGORIES, parse_slot, search_rooms
from .views import problem

bp = Blueprint('assistant', __name__)


def deepseek_reply(key, messages):
    payload = {
        'model': os.environ.get('DEEPSEEK_MODEL') or 'deepseek-flash',
        'messages': messages,
        'thinking': {'type': 'disabled'},
        'response_format': {'type': 'json_object'},
        'max_tokens': 900,
    }
    req = Request('https://api.deepseek.com/chat/completions',
                  data=json.dumps(payload).encode(),
                  headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    with urlopen(req, timeout=25) as response:
        reply = json.load(response)['choices'][0]['message']['content']
    result = json.loads(reply)
    if not isinstance(result, dict):
        raise ValueError('Expected a JSON object')
    return result


@bp.get('/assistant')
@login_required
def page():
    return render_template('assistant.html', configured=bool(os.environ.get('DEEPSEEK_API_KEY', '').strip()))


@bp.post('/assistant/chat')
@login_required
def chat():
    key = os.environ.get('DEEPSEEK_API_KEY', '').strip()
    if not key:
        return jsonify(error=tr('DeepSeek is not configured on the server.', '服务器尚未配置 DeepSeek。')), 503
    try:
        history = json.loads(request.form.get('history', '[]'))
        if not isinstance(history, list) or not 1 <= len(history) <= 11:
            raise ValueError
        for turn in history:
            if (not isinstance(turn, dict) or set(turn) != {'role', 'content'}
                    or turn['role'] not in ('user', 'assistant')
                    or not isinstance(turn['content'], str) or not 1 <= len(turn['content']) <= 2000):
                raise ValueError
        if history[-1]['role'] != 'user':
            raise ValueError
    except ValueError:
        return jsonify(error=tr('Invalid chat message.', '聊天消息无效。')), 400

    factory = current_app.extensions['study_sessions']
    with factory() as db:
        buildings = db.execute(select(Building.id, Building.code, Building.name)).all()
    catalog = {row.id: f'{row.code} {row.name}' for row in buildings}
    instruction = (
        f'You are the Nook campus study-room assistant. Campus local time: {datetime.now():%Y-%m-%d %H:%M}. '
        'Answer in the user’s language. Ask for missing or ambiguous booking details. '
        'Only use this JSON format for a room search or booking request with date and start/end known: '
        '{"action":"search","day":"YYYY-MM-DD","start":"HH:MM","end":"HH:MM","capacity":1,'
        '"building_id":null,"category":"","feature":"","room_number":""}. '
        'Use capacity 1 if unspecified. Category must be discussion, meeting, study, art, or empty. '
        'Feature is an English room facility tag, e.g. Whiteboard. Use an exact room number if specified. '
        'Use null building_id only when the user did not specify a building. Ask if it cannot be resolved. '
        'For all other requests output {"action":"reply","text":"..."} including follow-up questions. '
        'The server displays available rooms with links to the real confirmation page. '
        'Never claim a reservation has been placed. Availability refers only to this local demo system. '
        f'Building catalog: {json.dumps(catalog, ensure_ascii=False)}'
    )
    messages = [{'role': 'system', 'content': instruction}, *history]
    try:
        intent = deepseek_reply(key, messages)
    except HTTPError as exc:
        current_app.logger.warning('DeepSeek returned HTTP %d', exc.code)
        return jsonify(error=tr('DeepSeek rejected the request. Check the server key, balance, and model.',
                                'DeepSeek 拒绝了请求。请检查服务器密钥、余额和模型配置。')), 502
    except (URLError, OSError, ValueError, KeyError, IndexError, TypeError):
        return jsonify(error=tr('DeepSeek is unavailable. Try again shortly.', '暂时无法连接 DeepSeek，请稍后重试。')), 502

    if intent.get('action') == 'search':
        return room_results(factory, catalog, intent)
    answer = intent.get('text')
    if not isinstance(answer, str) or not answer.strip():
        return jsonify(error=tr('DeepSeek returned an empty reply.', 'DeepSeek 返回了空回复。')), 502
    return jsonify(reply=answer[:1800])


def room_results(factory, catalog, intent):
    day, start, end = (intent.get(field) for field in ('day', 'start', 'end'))
    building, capacity = intent.get('building_id'), intent.get('capacity', 1)
    feature, category, room_number = (intent.get(field, '') for field in ('feature', 'category', 'room_number'))
    try:
        start_at, end_at = parse_slot(day, start, end)
        if (type(capacity) is not int or not 1 <= capacity <= 100
                or (building is not None and (type(building) is not int or building not in catalog))
                or not all(isinstance(value, str) and len(value) <= 100 for value in (feature, category, room_number))
                or category not in ('', *RESOURCE_CATEGORIES)):
            raise BookingError('invalid')
    except BookingError as exc:
        return jsonify(reply=problem(exc.code))

    with factory() as db:
        matches = search_rooms(db, start_at, end_at, building, capacity, True, feature, category)
        rooms = [{
            'label': f'{room.building.code} · {room.room_number}',
            'capacity': room.capacity,
            'url': url_for('views.book', room_id=room.id, day=day, start=start, end=end),
        } for room, _ in matches if not room_number or room.room_number.casefold() == room_number.strip().casefold()]
    slot = f'{day} {start}–{end}'
    if not rooms:
        return jsonify(reply=tr(f'No matching rooms for {slot}. Try another time or location.',
                                f'{slot} 没有符合条件的空房，可以换一个时段或地点。'))
    return jsonify(reply=tr(f'{slot} · {len(rooms)} matching rooms. Choose a room to confirm your booking.',
                            f'{slot} 有 {len(rooms)} 间符合条件的空房。选择房间后可确认预约。'),
                   rooms=rooms[:8])
