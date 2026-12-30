# HLD System Design Interviewer Specs

This folder holds private mock-interviewer specs for High-Level System Design (HLD) rounds, kept separate from the Obsidian Excalidraw canvases so prompts stay spoiler-free.

Every spec file combines two private sections:

- **Turn-1 opening prompt and predetermined clarifications:** passive answers released strictly when the candidate asks the corresponding question, plus deep-dive wrenches and a 4-rung hint ladder.
- **45-to-60-minute ground-truth architecture and optimal clarifying checklist:** back-of-the-envelope math, core API and data model, ASCII architecture flow, deep-dive tradeoffs, and Hire vs. No Hire grading signals.

## How Interviewers Use This Folder

- Before Turn 1 of any HLD mock interview (see [MOCK_INTERVIEWER.md](../../MOCK_INTERVIEWER.md)), load the matching spec silently as your private reference.
- Never show, open, quote, cite, or reveal either section of a spec file to the candidate during the round.
- Deliver only the neutral 1-2 sentence opening prompt on Turn 1 (with no scale numbers leaked). Release predetermined clarifications strictly when asked, bounce architecture choices back to the candidate, and use the ground-truth section only for deep-dive probing and post-interview grading.

## Source Mapping

- `01` through `20` map to Excalidraw canvases under `Work Vault/CS Notes/System Design/Practice/`.
- `21` through `40` map to catalog-only entries in `Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md`.

## Index (40 Specs)

- [01 - URL Shortener](01_url_shortener.md)
- [02 - Distributed Rate Limiter](02_distributed_rate_limiter.md)
- [03 - Distributed Cache](03_distributed_cache.md)
- [04 - Social News Feed](04_social_news_feed.md)
- [05 - Real-Time Chat System](05_real_time_chat_system.md)
- [06 - Notification Service](06_notification_service.md)
- [07 - Video Streaming Platform](07_video_streaming_platform.md)
- [08 - Cloud File Storage and Sync](08_cloud_file_storage_and_sync.md)
- [09 - Web Crawler](09_web_crawler.md)
- [10 - Search Autocomplete](10_search_autocomplete.md)
- [11 - Distributed Key-Value Store](11_distributed_key_value_store.md)
- [12 - Distributed Message Queue](12_distributed_message_queue.md)
- [13 - Distributed Task Scheduler](13_distributed_task_scheduler.md)
- [14 - Ride-Hailing Service](14_ride_hailing_service.md)
- [15 - Ticket Booking System](15_ticket_booking_system.md)
- [16 - Payment Processing System](16_payment_processing_system.md)
- [17 - Metrics Monitoring and Alerting](17_metrics_monitoring_and_alerting.md)
- [18 - Real-Time Top-K Analytics](18_real_time_top_k_analytics.md)
- [19 - Collaborative Document Editor](19_collaborative_document_editor.md)
- [20 - LLM Serving and RAG Platform](20_llm_serving_and_rag_platform.md)
- [21 - Distributed Unique ID Generator (Snowflake)](21_distributed_unique_id_generator.md)
- [22 - Content Delivery Network (CDN)](22_content_delivery_network.md)
- [23 - Live Commenting and Presence System](23_live_commenting_and_presence.md)
- [24 - Video Conferencing and WebRTC Signaling](24_video_conferencing_webrtc.md)
- [25 - Photo Sharing and Image Pipeline](25_photo_sharing_image_pipeline.md)
- [26 - Pastebin / Ephemeral Text Hosting](26_pastebin_ephemeral_text.md)
- [27 - Distributed Object Storage (S3-Style)](27_distributed_object_storage.md)
- [28 - Web Search Engine](28_web_search_engine.md)
- [29 - Proximity and Geospatial Search (Yelp / Maps)](29_proximity_geospatial_search.md)
- [30 - E-Commerce Faceted Product Search](30_ecommerce_faceted_search.md)
- [31 - Distributed Lock and Configuration Service](31_distributed_lock_config_service.md)
- [32 - Multi-Region SQL Database](32_multi_region_sql_database.md)
- [33 - Hotel / Airline Reservation System](33_hotel_airline_reservation.md)
- [34 - Stock Exchange / Limit Order Book](34_stock_exchange_order_book.md)
- [35 - Distributed Log Aggregation and Search](35_distributed_log_aggregation.md)
- [36 - Distributed Tracing System](36_distributed_tracing_system.md)
- [37 - A/B Testing and Feature Flag Platform](37_ab_testing_feature_flags.md)
- [38 - CI/CD Build and Code Execution Sandbox](38_cicd_code_execution_sandbox.md)
- [39 - ML Feature Store and Real-Time Ranking Pipeline](39_ml_feature_store_ranking.md)
- [40 - Webhooks Delivery Platform](40_webhooks_delivery_platform.md)
