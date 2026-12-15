import args
from random import random
from input import Input
from scheduler import LagrScheduler, BruteForceScheduler


if __name__ == '__main__':
    args.__init__()
    input = Input.generate(n=args.AIRPLANE_COUNT, seed=args.SEED)
    s = LagrScheduler(input, args.LAGR_COEFFICIENT)
    s.schedule()

    visited = set()
    total = 0
    for airport, schedule in s.airport_scheduler.items():
        print(airport.name)
        print('\tDepartures')

        for a, gate in schedule.schedule.departures:
            print(f'\t\t{a.airplane.departure_time}', gate, a.airplane.name, a.airplane.route[0].name, '->', a.airplane.route[1].name)
            if not a.airplane.name in visited:
                visited.add(a.airplane.name)
                total += a.airplane.people
        print('\tArrivals')
        for a, gate in schedule.schedule.arrivals:
            print(f'\t\t{a.airplane.arrival_time}', gate, a.airplane.name, a.airplane.route[0].name, '->', a.airplane.route[1].name)
            if not a.airplane.name in visited:
                visited.add(a.airplane.name)
                total += a.airplane.people

    print('\n')
    bf_total = 0
    bf_visited = set()
    if args.COMPARE:
        s = BruteForceScheduler(input, args.COMPARE_MAX_AIRPLANE_COUNT)
        s.schedule()
        for airport, schedule in s.airport_scheduler.items():
            for a, gate in schedule.schedule.departures:
                if not a.airplane.name in bf_visited:
                    bf_visited.add(a.airplane.name)
                    bf_total += a.airplane.people
            for a, gate in schedule.schedule.arrivals:
                if not a.airplane.name in bf_visited:
                    bf_visited.add(a.airplane.name)
                    bf_total += a.airplane.people
    print('Scheduled airplanes', len(visited))
    print('Total pople:', total)

    if args.COMPARE:
        print('OPT airplanes:', len(bf_visited))
        print('OPT:', bf_total)
        print('Approximation:', total / bf_total)