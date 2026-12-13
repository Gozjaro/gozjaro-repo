"""Check login and device dependency edges before a clean batch."""
from pathlib import Path
import tomllib

root = Path(__file__).resolve().parents[1]
order = (root / 'order/extra.txt').read_text().splitlines()
errors = []
for package, expected in {
    'gudev': {'glib2', 'systemd'},
    'upower': {'gudev>=238-2'},
    'gdm': {'pam>=1.7.3-2', 'systemd-pam>=256.11-2'},
    'login-pam': {'pam>=1.7.3-2', 'systemd-pam>=256.11-2'},
}.items():
    recipe = tomllib.loads((root / 'extra' / package / 'recipe.toml').read_text())
    deps = set(recipe['package']['depends'])
    for dep in sorted(expected - deps):
        errors.append(f'{package}: missing {dep}')
    for dep in sorted(deps & {'glib', 'libudev', 'libpam'}):
        errors.append(f'{package}: unresolved {dep}')
for chain in [('glib2', 'gudev', 'upower'), ('pam', 'systemd-pam', 'login-pam'), ('pam', 'systemd-pam', 'gdm')]:
    if any(order.count(name) != 1 for name in chain) or sorted(chain, key=order.index) != list(chain):
        errors.append(f'bad order: {chain}')
if errors:
    raise SystemExit('\n'.join(errors))
print('Login and device dependency checks passed')
