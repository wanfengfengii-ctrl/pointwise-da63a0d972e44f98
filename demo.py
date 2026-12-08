import json
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from filmwire import call, json_text, running_server
from screens.service import serve_screen
from sessions.service import serve_console


def read_example():
    path = Path(__file__).resolve().parent / 'examples' / 'weekend.json'
    return json.loads(path.read_text(encoding='utf-8'))


def install_example(console, front_origin, side_origin, example):
    for proof in example['proofs']:
        call(console, '/freeze', proof)
    return call(console, '/open', {'session': example['session'],
                                  'front': {**example['front'], 'origin': front_origin},
                                  'side': {**example['side'], 'origin': side_origin}})


def main():
    example = read_example()
    session = example['session']
    scope = {'session': session}
    front = example['front']['screen']
    side = example['side']['screen']
    with TemporaryDirectory(prefix='willow-demo-') as directory, ExitStack() as stack:
        base = Path(directory)
        console = stack.enter_context(running_server(serve_console(base / 'console.sqlite')))
        stations = {}
        for role in ('front', 'side'):
            screen = example[role]['screen']
            server = serve_screen(base / (role + '.sqlite'), session, screen, console)
            stations[screen] = stack.enter_context(running_server(server))
        install_example(console, stations[front], stations[side], example)

        def page(screen, action, revision):
            return call(stations[screen], action, {**scope, 'screen': screen, 'revision': revision})

        for role in ('front', 'side'):
            for revision in example[role]['playlist']:
                page(example[role]['screen'], '/load', revision)

        page(front, '/show', 'F1@1')
        page(side, '/show', 'S0@1')
        page(side, '/show', 'S1@1')
        targets = {**scope, 'request_id': 'opening-pair', 'front': front, 'front_revision': 'F1@1',
                   'side': side, 'side_revision': 'S1@1'}
        signed = call(console, '/check', targets)
        assert signed['status'] == 'signed', signed
        receipt = signed['receipt']
        pair = [[receipt[role]['revision'], receipt[role]['occurrence']] for role in ('front', 'side')]
        expected_pair = [['F1@1', 1], ['S1@1', 2]]
        assert pair == expected_pair, pair

        page(front, '/show', 'F2@1')
        page(front, '/show', 'F1@1')
        sealed = call(console, '/seal', scope)
        assert sealed['status'] == 'sealed', sealed
        saved = call(console, '/read', {'seal_id': sealed['handover']['seal_id']})
        assert saved == sealed['handover']
        sequences = [[[row['revision'], row['occurrence']] for row in screen['appearances']]
                     for screen in saved['screens']]
        expected_sequences = [[['F1@1', 1], ['F2@1', 2], ['F1@1', 3]], [['S0@1', 1], ['S1@1', 2]]]
        assert sequences == expected_sequences, sequences
        assert saved['receipts'] == [receipt]
        print(json_text({'receipt': receipt, 'handover': saved}))
        print('POINTWISE_SCENARIO ' + json_text({
            'case_id': 'v8.receipt_references_actual',
            'input': {'session': session, 'targets': targets,
                      'before_check': {'front': ['F1@1'], 'side': ['S0@1', 'S1@1']},
                      'after_check': {'front': ['F2@1', 'F1@1']}},
            'expected': expected_pair, 'actual': pair,
            'downstream_expected': expected_sequences, 'downstream_actual': sequences,
            'code_paths': ['screens/display.py', 'verification/decision.py', 'verification/receipts.py',
                           'handover/checks.py', 'handover/sequence.py', 'handover/lookup.py'],
            'oracle': 'Count actual switches on each screen in the scripted order. The first front '
                      'appearance and second side appearance overlap before the two later front switches.',
        }))


if __name__ == '__main__':
    main()
