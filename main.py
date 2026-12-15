import args
from input import Input, Airport
from scheduler import LagrScheduler, BruteForceScheduler, Schedule


# Gate sizes as they are called in the report
SIZE_NAME = {'SMALL': 'small', 'LARGE': 'medium', 'SUPER': 'large'}


def clock(minutes: float) -> str:
    """UTC minutes on the shared axis -> 'HH:MM', with (-1) / (+1) for the day before / after."""
    m = int(round(minutes))
    day, m = divmod(m, 24 * 60)
    suffix = '' if day == 0 else f' ({day:+d})'
    return f'{m // 60:02d}:{m % 60:02d}{suffix}'


def gate_summary(airport: Airport) -> str:
    g = airport.gates_by_size
    return ' / '.join(f"{g.get(size, 0)} {name}" for size, name in SIZE_NAME.items()) + f'  ({airport.gates} total)'


def print_table(airport: Airport, title: str, entries, kind: str) -> None:
    """One table of departures or arrivals, sorted by departure / arrival time."""
    def flight_time(entry):
        plane = entry[0].airplane
        return plane.departure_time if kind == 'DEP' else plane.arrival_time

    rows = sorted(entries, key=flight_time)
    print(f'   {title} ({len(rows)})')
    if not rows:
        return

    header = (f"     {'Time':<12}{'Gate':<5}{'Gate size':<11}{'Flight':<8}"
              f"{'Route':<12}{'Aircraft':<10}{'People':>6}   At gate")
    print(header)
    print('     ' + '-' * (len(header) - 5 + 20))
    for a, gate in rows:
        plane = a.airplane
        route = f'{plane.route[0].name}->{plane.route[1].name}'
        at_gate = f'{clock(a.get_required_time())} - {clock(a.get_available_time())}'
        print(f"     {clock(flight_time((a, gate))):<12}{gate:<5}{SIZE_NAME[airport.gate_sizes[gate]]:<11}"
              f"{plane.name:<8}{route:<12}{SIZE_NAME[plane.aircraft]:<10}{plane.people:>6}   {at_gate}")


def print_schedule(airport: Airport, schedule: Schedule) -> None:
    print(f'\n{airport.name}   gates: {gate_summary(airport)}')
    print_table(airport, 'Departures', schedule.departures, 'DEP')
    print_table(airport, 'Arrivals', schedule.arrivals, 'ARR')

def scheduled_people(schedules) -> tuple[int, int]:
    """(airplanes, people) that got a gate at both ends."""
    schedules = list(schedules)
    departed = {a.airplane for s in schedules for a, _ in s.departures}
    arrived = {a.airplane for s in schedules for a, _ in s.arrivals}
    flying = departed & arrived
    return len(flying), sum(p.people for p in flying)


if __name__ == '__main__':
    args.__init__()
    input = Input.generate(n=args.AIRPLANE_COUNT, seed=args.SEED)
    s = LagrScheduler(input, args.LAGR_COEFFICIENT)
    s.schedule(1_000)
    if args.DEBUG:
        print(f'[DEBUG] Lagrangian iterations: {s.iterations}')

    print('All times are UTC. (+1) / (-1) = the day after / before.')
    for airport, scheduler in s.airport_scheduler.items():
        print_schedule(airport, scheduler.schedule)

    planes, total = scheduled_people(sch.schedule for sch in s.airport_scheduler.values())

    print('\n' + '=' * 50)
    print(f'Seed:                {args.SEED}')
    print(f'Flights:             {len(input.airplanes)}')
    print(f'Gate share used:     {args.GATE_COUNT:g}')
    print('Gates per airport (small / medium / large):')
    for airport in input.airports:
        print(f'   {airport.name}: {gate_summary(airport)}')
    print(f'Scheduled airplanes: {planes}')
    print(f'Total people:        {total}')

    if args.COMPARE:
        bf = BruteForceScheduler(input, args.AIRPLANE_COUNT)
        bf.schedule()
        bf_planes, bf_total = scheduled_people(r.schedule for r in bf.airport_scheduler.values())
        print(f'OPT airplanes:       {bf_planes}')
        print(f'OPT people:          {bf_total}')
        print(f'Approximation:       {total / bf_total if bf_total else "n/a (no flights)"}')