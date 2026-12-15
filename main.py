
from input import Input
from scheduler import LagrScheduler

if __name__ == '__main__':
    input = Input.generate(n=100, seed=0)
    s = LagrScheduler(input, 2.0)
    s.schedule()

    for airport, schedule in s.airport_scheduler.items():
        print(airport.name)
        print('\tDepartures')
        for a, gate in schedule.schedule.departures:
            print(f'\t\t{a.airplane.departure_time}', gate, a.airplane.name, a.airplane.route[0].name, '->', a.airplane.route[1].name)
        print('\tArrivals')
        for a, gate in schedule.schedule.arrivals:
            print(f'\t\t{a.airplane.arrival_time}', gate, a.airplane.name, a.airplane.route[0].name, '->', a.airplane.route[1].name)