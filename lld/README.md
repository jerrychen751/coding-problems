# Low-Level Design (LLD)

Practice problems, multi-file projects, and backend systems components for low-level and object-oriented design interviews.

## Directory Layout

- [systems/](systems/) - Single-file object-oriented system design problems (34 problems; unfinished starters carry a `todo_` prefix, which is removed once implemented)
- [projects/](projects/) - Multi-file LLD projects with their own package layout and test suites
- [components/](components/README.md) - Systems Components Practice Bank (40-component roadmap, 20 starter exercises with co-located `unittest` suites)
- [interviewer_specs/](interviewer_specs/README.md) - Private mock-interviewer clarifications and 45-to-60-minute ground-truth grading notes for all 75 LLD problems (kept separate from code files; do not open before attempting a problem)
- [Design Patterns](../design_patterns/README.md) - Standalone design-pattern reference catalog at the repository root

## Multi-File Projects

- [Procurement Form System](projects/procurement_form/README.md) - Multi-file procurement form workflow with unit tests

## Systems Components

- [Systems Components Practice Bank](components/README.md) - Full 40-component catalog and test runner (`python3 lld/components/run_tests.py`)
- [LRU Cache](components/todo_lru_cache.py) - O(1) cache with `peek`, `delete`, `resize`, and stats
- [Pub/Sub Message Broker](components/todo_pub_sub_broker.py) - Hierarchical topic broker with wildcard matching and delivery isolation

## Single-File Systems Problems

Unfinished single-file starters carry a `todo_` prefix -> remove `todo_` once implemented.

### Easy

- [Design Parking Lot](systems/parking_lot.py)
- [Design Stack Overflow](systems/todo_stack_overflow.py)
- [Design a Vending Machine](systems/todo_vending_machine.py)
- [Design Logging Framework](systems/todo_logging_framework.py)
- [Design Traffic Signal Control System](systems/todo_traffic_signal.py)
- [Design Coffee Vending Machine](systems/todo_coffee_vending_machine.py)
- [Design a Task Management System](systems/todo_task_manager.py)

### Medium

- [Design ATM](systems/todo_atm.py)
- [Design LinkedIn](systems/todo_professional_network.py)
- [Design Tic Tac Toe Game](systems/todo_tic_tac_toe.py)
- [Design an Elevator System](systems/elevator_system.py)
- [Design Car Rental System](systems/todo_car_rental.py)
- [Design an Online Auction System](systems/todo_auction.py)
- [Design Hotel Management System](systems/todo_hotel_management.py)
- [Design a Digital Wallet Service](systems/todo_digital_wallet.py)
- [Design Airline Management System](systems/todo_airline_management.py)
- [Design a Library Management System](systems/todo_library_management.py)
- [Design a Social Network like Facebook](systems/todo_social_network.py)
- [Design Restaurant Management System](systems/todo_restaurant_management.py)
- [Design a Concert Ticket Booking System](systems/todo_concert_booking.py)
- [Design a Ticket Reservation System](systems/ticket_reservation.py)
- [Design an Expense-Sharing System](systems/expense_sharing.py)
- [Design a Session Load Balancer](systems/session_load_balancer.py)

### Hard

- [Design a Cricket Information System](systems/todo_cricket_info.py)
- [Design Splitwise](systems/todo_splitwise.py)
- [Design Chess Game](systems/todo_chess.py)
- [Design a Snake and Ladder Game](systems/todo_snake_and_ladder.py)
- [Design Ride-Sharing Service like Uber](systems/todo_ride_sharing.py)
- [Design Course Registration System](systems/todo_course_registration.py)
- [Design Movie Ticket Booking System](systems/todo_movie_booking.py)
- [Design Online Shopping System like Amazon](systems/todo_ecommerce_store.py)
- [Design Online Stock Brokerage System](systems/todo_stock_brokerage.py)
- [Design Music Streaming Service like Spotify](systems/todo_music_streaming.py)
- [Design Online Food Delivery Service like Swiggy](systems/todo_food_delivery.py)
