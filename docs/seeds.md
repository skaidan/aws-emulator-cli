# Seeds: reproducible starting data

The emulator keeps everything in memory: stopping or restarting it loses it all. A **seed** is a YAML file describing what you want inside (buckets with objects, queues, tables with items, topics with subscriptions, secrets, parameters, Kinesis streams, Lambda functions from your local code with their triggers, Step Functions state machines, EventBridge rules, API Gateway APIs and Cognito user pools with their users, KMS keys with their aliases, ECR repositories, Glue databases and tables, ACM certificates, Route 53 hosted zones with their records, SES identities, AppConfig applications with their hosted configuration, EventBridge Scheduler schedules and Pipes, CloudWatch alarms) so you can recreate it with one command.

```bash
awsemu seed apply seed.yaml          # apply to an emulator that's already running
awsemu start --seed seed.yaml        # start and apply
awsemu reset --seed seed.yaml        # empty it (restart) and apply
awsemu seed validate seed.yaml       # check the file without touching the emulator
awsemu seed export -o seed.yaml      # save what's there now as a seed
```

There's a full example in [`examples/seed.yaml`](../examples/seed.yaml).

There is no section for CloudFormation stacks: seeds are the recommended way to create state, and `awsemu stack deploy` checks that a template's resources are really there (see [CloudFormation](services.md#cloudformation)).

## Format

```yaml
version: 1          # optional; this awsemu reads version 1

buckets:
  - name: photos
    objects:
      - {key: hello.txt, content: "hello"}         # text
      - {key: config.json, json: {debug: true}}    # JSON (stored formatted)
      - {key: web/, from: ./site}                  # a whole local folder
      - {key: logo.png, from: ./img/logo.png}      # a local file

queues:
  - name: jobs-dlq
  - name: jobs
    dlq: jobs-dlq            # dead-letter queue
    max_receive: 3           # receives before going to the DLQ (default 5)
    visibility_timeout: 30
    delay: 0
  - name: invoices.fifo
    fifo: true
    content_dedup: true

tables:
  - name: users
    pk: id                   # partition key: NAME or NAME:S|N|B (S by default)
    sk: created:N            # sort key (optional)
    items:
      - {id: u1, created: 1, name: Ana, tags: [admin]}
    items_from: ./users.json # one object or a list, JSON or YAML (optional)

topics:
  - name: orders
    fifo: false
    subscriptions:
      - sqs: jobs                  # creates the subscription and the queue policy
        raw: true                  # without the SNS JSON envelope
        filter: {kind: [new]}      # filter policy
      - lambda: process-order      # adds the invoke permission

secrets:
  - name: db/password
    value: s3cr3t
  - name: db/config
    value: {host: db, port: 5432}  # mappings and lists are stored as JSON
    description: local connection

parameters:
  - {name: /app/host, value: localhost}
  - {name: /app/key, value: abc, type: SecureString}
  - {name: /app/hosts, value: [a, b, c]}     # a list is a StringList

streams:
  - name: clicks
    shards: 2                  # default 1
    retention_hours: 48        # default 24

functions:
  - name: resize
    code: ./functions/resize   # a folder, a single file or a .zip
    handler: app.handler       # guessed from the code if omitted (like 'awsemu lambda deploy')
    runtime: python3.12        # guessed too
    env: {BUCKET: photos}
    timeout: 30                # seconds (default 3)
    memory: 256                # MB (default 128)
    deps: true                 # install the folder's requirements.txt into the package (default true)
    triggers:                  # event source mappings
      - {sqs: jobs, batch_size: 5}
      - {kinesis: clicks, starting_position: TRIM_HORIZON}   # TRIM_HORIZON by default

state_machines:
  - name: order-flow
    definition: ./flows/order.asl.json   # a .json or .yaml file, or the definition inline
    express: false                       # EXPRESS instead of STANDARD

rules:
  - name: orders-created
    bus: default               # other buses are created if missing
    pattern: {source: [app.orders]}
    targets:
      - sqs: jobs              # sets the queue policy
      - lambda: resize         # adds the invoke permission
      - stepfunctions: order-flow
        input: {from: rule}    # optional: a fixed input instead of the event
  - name: nightly
    schedule: rate(1 day)      # instead of a pattern
    targets: [{kinesis: clicks}, {sns: alerts}]

apis:
  - name: orders               # an HTTP API: every route goes to this function (quick create)
    function: resize           # adds the permission API Gateway needs; warns if it isn't in the seed
  - name: legacy               # an imported definition (YAML or JSON), instead of 'function'
    openapi: ./api/legacy.yaml
    type: rest                 # rest or http (default http)
    stage: dev                 # REST only: deployed to this stage (default dev)

user_pools:
  - name: shop
    clients: [web]             # app clients, no secret (default: one called "app")
    users:
      - email: ana@example.com
        password_env: SHOP_ANA_PASSWORD   # read from the environment when you apply
        attributes: {name: Ana}           # optional
      - {email: bob@example.com, password: "Passw0rd!x"}   # or the password itself
    identity_pool: true        # optional: an identity pool for this pool, with an authenticated role

kms_keys:
  - aliases: [alias/my-app, alias/my-app-old]   # the first one names the key; each starts with alias/
    description: App data key  # optional
    key_spec: SYMMETRIC_DEFAULT   # optional (also RSA_2048, ECC_NIST_P256...); can't change later
    key_usage: ENCRYPT_DECRYPT    # optional (also SIGN_VERIFY...); can't change later
    policy: {Version: "2012-10-17", Statement: [...]}   # optional: the key policy, as a mapping

repositories:
  - name: shop/api              # lowercase letters, digits and . _ - ; a / separates parts
    scan_on_push: true          # optional (default false)
    tag_mutability: IMMUTABLE   # optional (MUTABLE, the default, or IMMUTABLE)
    lifecycle_policy:           # optional: the policy, as a mapping
      rules:
        - {rulePriority: 1, selection: {tagStatus: any, countType: imageCountMoreThan, countNumber: 10}, action: {type: expire}}

glue_databases:
  - name: shop                    # lowercase letters, digits, _ and - (Glue lowercases names)
    description: Shop reports     # optional
    tables:
      - name: orders
        location: s3://shop-assets/reports/orders/   # the objects the table reads: put them in a bucket of this seed
        format: csv               # csv, json (one object per line) or parquet
        header: true              # csv only: the first line is a header (optional)
        columns: {id: int, customer: string, total: double}   # in order; Hive types (also array<...>, decimal(10,2))
        partitions: {dt: string}  # optional partition keys (the seed doesn't create partitions)

certificates:                     # ACM: requested, never imported (see the services guide)
  - domain: shop.example.com
    alternative_names: [www.shop.example.com]   # optional
    validation: DNS               # optional (DNS is the only one)

hosted_zones:                     # Route 53
  - name: shop.example.com
    records:                      # optional; NS and SOA of the zone itself are made by Route 53
      - {name: www.shop.example.com, type: A, ttl: 60, values: [10.0.0.10, 10.0.0.11]}   # ttl: 300 if left out
      - {name: api.shop.example.com, type: CNAME, values: [www.shop.example.com]}
  - {name: internal.example.com, private: true, vpc: vpc-0123456789abcdef0}   # a private zone needs its VPC

alarms:                           # CloudWatch metric alarms
  - name: slow-checkout
    namespace: Shop
    metric: CheckoutLatency
    dimensions: {service: api}    # optional
    statistic: Average            # Average (default), Sum, Minimum, Maximum or SampleCount
    period: 60                    # seconds (default 60)
    evaluation_periods: 1         # default 1
    threshold: 500
    comparison: GreaterThanThreshold   # also GreaterThanOrEqualToThreshold, LessThanThreshold, LessThanOrEqualToThreshold
    actions: [{topic: order-events}]   # optional: SNS topics of this seed, or {arn: ...}
    description: Checkout is slow      # optional

sampling_rules:                   # X-Ray
  - name: checkout
    priority: 100                 # 1-9999, one rule per priority
    fixed_rate: 0.5               # 0-1
    reservoir_size: 1             # per second, default 0
    service_name: shop            # also host, http_method, url_path, resource_arn, service_type: all '*' by default

table_buckets:                    # S3 Tables: Iceberg tables, never data
  - name: shop-lake
    namespaces:
      - name: sales
        tables: [{name: orders}, {name: refunds}]   # format: ICEBERG, the only one

vector_buckets:                   # S3 Vectors: indexes, never vectors
  - name: shop-embeddings
    indexes:
      - {name: docs, dimension: 384, distance: cosine}   # distance: cosine (default) or euclidean; data_type: float32

email_identities:
  - {name: noreply@example.com}   # an email address (has an @) ...
  - {name: example.com}           # ... or a domain (has a dot)

appconfig:
  - name: shop
    description: The shop          # optional
    environments: [dev, prod]      # created if missing
    profiles:
      - name: features
        type: AWS.AppConfig.FeatureFlags   # optional; AWS.Freeform (default) or this one
        content:                   # a mapping is sent as JSON, text as text/plain
          version: "1"
          flags: {dark-mode: {name: dark-mode}}
          values: {dark-mode: {enabled: true}}
      - {name: motd, content: "Welcome", content_type: text/plain}   # content_type is optional

delivery_streams:
  - name: clicks
    source: {stream: clicks-raw}   # optional: read a Kinesis stream (or {arn: ...}); default: direct puts
    s3:
      bucket: analytics            # required
      prefix: clicks/              # optional
      buffer_seconds: 60           # optional: 60-900 (default 300)
      buffer_mb: 5                 # optional: 1-128 (default 5)
      compression: GZIP            # optional: UNCOMPRESSED (default), GZIP, ZIP, Snappy, HADOOP_SNAPPY
    role: arn:aws:iam::000000000000:role/firehose   # optional: default, a role awsemu creates

schedules:
  - name: nightly
    group: default             # optional; the group is created if missing
    expression: cron(0 2 * * ? *)   # rate(...), cron(...) or at(2030-01-01T09:00:00)
    timezone: Europe/Madrid    # optional (default UTC)
    enabled: true              # optional
    description: Close the day # optional
    target: {queue: orders}    # exactly one of queue, function, topic or arn
    input: {task: close-day}   # optional: text, or a mapping sent as JSON

pipes:
  - name: orders-to-fn
    source: {queue: orders}    # exactly one of queue, stream (Kinesis), table (its DynamoDB stream) or arn
    target: {function: handle-order}   # exactly one of queue, function, topic, bus or arn
    filter: {body: {type: [order]}}    # optional: an EventBridge event pattern
    enabled: true              # optional
    description: Orders to the handler # optional
```

`apis` match by name. `function:` creates an HTTP API with a `$default` route and stage (re-applying reports `unchanged`, or `updated` when the function changed). `openapi:` imports the definition under the seed's `name` (it replaces the file's `info.title`); a REST API is deployed to `stage`, an HTTP API gets the `$default` stage with auto-deploy. Applying again overwrites an imported API with the file and deploys it again, so it always reports `updated`. HTTP APIs import JSON only, so awsemu converts YAML. Nothing is deleted. `seed export` writes the `function:` form and notes the APIs it leaves out (export those with `aws apigateway get-export`).

`user_pools` match by name, and so do their clients (`name/client`) and users (`name/email`). A new pool gets the clients you list (`app` if you list none) with password, refresh-token and admin sign-in flows. A user is created confirmed, with its email verified, no email sent and a permanent password (so `awsemu cognito token` works at once). Give exactly one of `password` (plain text in the seed, like `secrets`, so keep such seeds out of version control) or `password_env` (the name of an environment variable; applying fails for that user when it isn't set). A user that exists gets its password and attributes set again and reports `updated`, so applying always resets the passwords to the seed's; nothing is deleted (users and clients you leave out stay). `identity_pool: true` creates the identity pool `NAME-ids`, which trusts every client of the pool and lets only signed-in users in, and the role `NAME-authenticated` (trust: `cognito-identity.amazonaws.com`, `sts:AssumeRoleWithWebIdentity`) for its authenticated identities; `awsemu cognito credentials` then turns a user's token into credentials for that role. `seed export` (and so `snapshot save`) writes pools, clients and `identity_pool: true`, but not users: their passwords can't be read, so a restore couldn't sign them in. A note says how many users each pool had; list them under `users:` yourself. `seed import` leaves user pools out: their users are personal data.

`kms_keys` match by their first alias: if it exists, so does the key. A new key is created with the description, `key_spec` (default `SYMMETRIC_DEFAULT`), `key_usage` (default `ENCRYPT_DECRYPT`) and `policy` you give (AWS's default key policy when you give none), and every alias in the list is pointed at it. A key that exists gets a new description, a new policy and the aliases it lacks, only when they differ (the result is `updated`, or `unchanged`); an alias of another key, or a different `key_spec` or `key_usage`, fails that entry (a key can't change them: delete it or use another alias). Nothing is deleted. Aliases starting with `alias/aws/` are AWS's, and keys waiting for deletion are ignored. `seed export` (and `snapshot save`) and `seed import` write one entry per customer-managed key that has an alias: the description, `key_spec` and `key_usage` when they aren't the defaults, and `policy` unless it's the default key policy (one statement, "Enable IAM User Permissions"); a note counts the keys without an alias. Key material is never read, so a restored or imported key is a new key.

`delivery_streams` match by name, and only S3 destinations (ExtendedS3) are known to seeds. A new delivery stream is created (waiting up to 30 s for `ACTIVE`) with the role `awsemu-firehose-role`, which awsemu creates, or the `role:` you give. A `source: {stream: NAME}` makes it read that Kinesis stream (awsemu lets its own role read it); without one, you put records in it directly (`awsemu firehose put`). One that exists is updated (`UpdateDestination`) when its bucket, prefix, buffering, compression or given role differ, and reports `unchanged` otherwise; its source can't change (the entry fails: delete the stream first), and neither can a stream whose destination isn't S3. Nothing is deleted. The bucket (and the Kinesis stream) must exist: the seed's `buckets` and `streams` are applied first, and a bucket or stream outside the seed is warned about. `seed export` (and `snapshot save`) writes S3 delivery streams (leaving out the role when it's awsemu's own) and notes the others it skips. `seed import` keeps only those whose bucket (and Kinesis source) it imported too, and never copies roles. The emulator doesn't write the records to the bucket (see the [services guide](services.md#firehose)).

`schedules` match by group and name (`name`, or `group/name` outside the default group); `pipes` by name. A schedule or pipe needs a role, which awsemu creates (`awsemu-scheduler-role`, `awsemu-pipes-role`); give `role:` (an ARN) to use another. A new schedule creates its group if missing; one that exists is updated when the expression, time zone, state, description, input or target differ, and reports `unchanged` otherwise. A pipe is updated when its target, role, state, description or filter differ, after waiting for the emulator to finish creating it; a pipe's source can't change (the entry fails: delete the pipe first), and neither can a `table:` source without a stream. Nothing is deleted. `queue`, `function`, `topic` and `stream` take names, like rule targets; the other seed sections they name are warned about when missing from the file. `seed export` (and `snapshot save`) writes shortcuts where it can (`arn:` otherwise) and leaves out the role when it's awsemu's own. `seed import` keeps only the schedules and pipes whose target and source it imported too (queues, topics, streams and tables; never functions) and never copies roles. The emulator stores them but may not run them (see the [services guide](services.md#scheduler-and-pipes)).

`repositories` match by name. A new repository is created with the `scan_on_push` (default `false`) and `tag_mutability` (default `MUTABLE`) you give, and its `lifecycle_policy` if any (sent as JSON). One that exists is updated, only for the fields you wrote, when scanning, tag mutability or the lifecycle policy differ (the result is `updated`, or `unchanged`); a field you leave out is left as it is. Nothing is deleted, and images are never part of a seed (see [ECR](services.md#ecr)). `seed export` (and `snapshot save`) and `seed import` write the name, `scan_on_push` when true, `tag_mutability` when `IMMUTABLE` and the lifecycle policy when there is one; a note counts what an import read.

`glue_databases` match by name, and their tables by name within the database. A missing database is created with its `description`; a missing table is created as an external table (`classification`, input and output format and SerDe for its `format`: OpenX `JsonSerDe` for json, `LazySimpleSerDe` with a comma for csv, `ParquetHiveSerDe` for parquet; `header: true` sets `skip.header.line.count`). One that exists is updated when its location, format, header, columns or partition keys differ (columns and types are compared in lower case, as Glue stores them), and reports `updated`; otherwise `unchanged`. Nothing is deleted and no data is touched: the objects at `location` are yours, and a seed can put them there with `buckets`. Query them with [`awsemu athena query`](services.md#athena).

`certificates` match by `domain`: when no certificate has that domain, one is requested (`RequestCertificate`, DNS validation, with the `alternative_names`) and reports `created` with its ARN; if one exists, whatever its type or status, it is `unchanged` (a certificate's names can't change). Nothing is deleted, and **private keys are never part of a seed**: certificates you import (`ImportCertificate`) are left out of `seed export`, snapshots and `seed import --profile` with a note. The emulator never validates requested certificates (see [ACM](services.md#acm)). `seed export` and `seed import` write `domain` and `alternative_names` of the requested ones.

`hosted_zones` match by name and by `private` (a public and a private zone may share a name). A missing zone is created (public, or private in `vpc`, in the emulator's Region) with `CallerReference` `awsemu-NAME.-public` (or `-private`); records are compared with what the zone has, by name and type, and only those that differ (another TTL or other values, in any order) are sent as one `UPSERT` batch, so the result is `created`, `updated` or `unchanged`. Names are case-insensitive and a final dot is optional; `*` works in names (`*.shop.example.com`). Records are plain (`values` are the record's texts: `"v=spf1 -all"` with its quotes for TXT, `10 mail.example.com` for MX); alias records aren't part of a seed. Nothing is deleted: not zones, not records you no longer list, and the apex NS and SOA stay as Route 53 made them. `seed export` writes zones with their records (without the apex NS and SOA, aliases noted; a private zone with its `vpc`); `seed import` leaves private zones out with a note, since their VPC doesn't exist locally. See [Route 53](services.md#route-53).

`alarms` match by name and are metric alarms on one metric. A missing alarm is created and reports `created`; an existing one is compared field by field (namespace, metric, dimensions, statistic, period, evaluation periods, threshold, comparison, description and actions) and replaced with `PutMetricAlarm` when anything differs (`updated`), otherwise `unchanged`. `actions` are `{topic: NAME}` (an SNS topic, warned about when it isn't in the file) or `{arn: ...}`, and run when the alarm goes to `ALARM`. Nothing is deleted. Composite alarms, metric math and percentile alarms are not part of a seed: `seed export` and `seed import` leave them out with a note, and `seed import` keeps only actions to topics it imported too. See [CloudWatch alarms](services.md#cloudwatch-alarms).

`sampling_rules` match by name. A missing rule is created (`created`); an existing one is compared on priority, rate, reservoir and the six matchers (`*` when the seed leaves one out) and updated in place when anything differs (`updated`), otherwise `unchanged`. Nothing is deleted, and the `Default` rule is only touched when the seed names it. Groups aren't a seed section: they're listed by `overview` and `describe`. `seed export` and `seed import` write the rules (not `Default`, and not rules with attributes, noted). See [X-Ray](services.md#x-ray).

`table_buckets` match by name, then namespace and table names inside them: what's missing is created (`created`), what exists is `unchanged`, nothing changes or is deleted, and a failed bucket or namespace skips what is inside it. Tables are Iceberg tables without columns or data. `seed export` and `seed import` write the names only. See [S3 Tables](services.md#s3-tables).

`vector_buckets` match by name, then index name. Missing buckets and indexes are created; an existing index with the same `dimension`, `distance` and `data_type` is `unchanged`, and one that differs is `failed` ("an index can't be changed"): the dimension and the metric are fixed when it is made. Nothing is deleted, and vectors are never copied. `seed export` and `seed import` write buckets and index settings. See [S3 Vectors](services.md#s3-vectors).

`email_identities` match by name: a missing one is created (`verify_email_identity` or `verify_domain_identity`, so the SES v2 API sees it too) and reports `created`, an existing one `unchanged`; nothing is deleted. The emulator verifies identities created this way a few seconds later, without an email or DNS, so mail can be sent from them (and to them: the emulator checks recipients too, except `*@simulator.amazonses.com`). `seed export` (and `snapshot save`) and `seed import` write the names; the status isn't part of a seed.

`appconfig` entries match by application name, then environment and profile names; profiles are always hosted. For each profile awsemu creates what's missing, adds a hosted version only when the content or content type differs from the latest one (JSON is compared as data, and the timestamps the service adds to feature flags are ignored), and makes sure every environment listed has that latest version deployed. It reports `created`, `updated` (`version 2, deployed to dev, prod`) or `unchanged` per profile (`APP/PROFILE`), or per application when it has no profiles. The emulator serves a configuration only after a deployment, and the predefined `AppConfig.AllAtOnce` strategy bakes for ten minutes, during which the environment takes no other deployment; so awsemu creates its own strategy, `awsemu-all-at-once` (no duration, no bake time), and waits up to 30 s for each deployment. A profile without `content` keeps its latest version (and deploys it where it isn't). Nothing is deleted, and an environment that's busy with a deployment of yours makes the profile fail. Read the result with `awsemu appconfig get APP ENV PROFILE`.

Every section is optional. Paths (`from`, `items_from`, `code`, `definition`) are relative to the seed file.

### Fields

| Section | Fields | Required |
| --- | --- | --- |
| `buckets` | `name`, `objects` | `name` |
| `buckets[].objects` | `key` and one of `content`, `json` or `from` | `key` + one of the three |
| `queues` | `name`, `fifo`, `content_dedup`, `visibility_timeout`, `delay`, `dlq`, `max_receive` | `name` |
| `tables` | `name`, `pk`, `sk`, `items`, `items_from` | `name`, `pk` |
| `topics` | `name`, `fifo`, `subscriptions` | `name` |
| `topics[].subscriptions` | one of `sqs` or `lambda`, `raw`, `filter` | `sqs` or `lambda` |
| `secrets` | `name`, `value`, `description` | `name`, `value` |
| `parameters` | `name`, `value`, `type` (`String`, `SecureString`, `StringList`), `description` | `name`, `value` |
| `streams` | `name`, `shards`, `retention_hours` | `name` |
| `functions` | `name`, `code`, `handler`, `runtime`, `env`, `timeout`, `memory`, `description`, `triggers` | `name`, `code` |
| `functions[].triggers` | one of `sqs` or `kinesis`, `batch_size`, `enabled`, `starting_position` (Kinesis) | `sqs` or `kinesis` |
| `state_machines` | `name`, `definition`, `express` | `name`, `definition` |
| `rules` | `name`, `bus`, `description`, one of `pattern` or `schedule`, `enabled`, `targets` (at most 5) | `name`, `pattern` or `schedule` |
| `rules[].targets` | one of `sqs`, `lambda`, `sns`, `stepfunctions` or `kinesis`, `input` | one of the five |
| `apis` | `name`, one of `function` or `openapi`, `type` (`rest`, `http`), `stage` (REST) | `name`, `function` or `openapi` |
| `user_pools` | `name`, `clients` (names), `users`, `identity_pool` | `name` |
| `delivery_streams` | `name`, `source`, `s3`, `role` | `name`, `s3` |
| `delivery_streams[].source` | one of `stream` or `arn` | one of them |
| `delivery_streams[].s3` | `bucket`, `prefix`, `buffer_seconds` (60-900), `buffer_mb` (1-128), `compression` | `bucket` |
| `kms_keys` | `aliases`, `description`, `key_spec`, `key_usage`, `policy` | `aliases` (not empty) |
| `repositories` | `name`, `scan_on_push`, `tag_mutability` (`MUTABLE`, `IMMUTABLE`), `lifecycle_policy` | `name` |
| `glue_databases` | `name`, `description`, `tables` (`name`, `location`, `format`: `csv`, `json` or `parquet`, `header`, `columns`, `partitions`) | `name`; tables: `name`, `location`, `format`, `columns` |
| `certificates` | `domain`, `alternative_names`, `validation` (`DNS`) | `domain` |
| `hosted_zones` | `name`, `private`, `vpc`, `records` | `name`; `vpc` when `private` |
| `hosted_zones[].records` | `name`, `type` (`A`, `AAAA`, `CAA`, `CNAME`, `MX`, `NAPTR`, `NS`, `PTR`, `SPF`, `SRV`, `TXT`), `ttl`, `values` | `name`, `type`, `values` |
| `alarms` | `name`, `namespace`, `metric`, `dimensions`, `statistic`, `period`, `evaluation_periods`, `threshold`, `comparison`, `actions` (`topic` or `arn`), `description` | `name`, `namespace`, `metric`, `threshold`, `comparison` |
| `sampling_rules` | `name`, `priority` (1-9999), `fixed_rate` (0-1), `reservoir_size`, `service_name`, `service_type`, `host`, `http_method`, `url_path`, `resource_arn` | `name`, `priority`, `fixed_rate` |
| `table_buckets` | `name` (3-63: lowercase, digits, hyphens), `namespaces` | `name` |
| `table_buckets[].namespaces` | `name` (lowercase, digits, underscores), `tables` (`name`, `format`: `ICEBERG`) | `name` |
| `vector_buckets` | `name` (3-63: lowercase, digits, hyphens), `indexes` | `name` |
| `vector_buckets[].indexes` | `name` (3-63: lowercase, digits, hyphens, dots), `dimension` (1-4096), `distance` (`cosine`, `euclidean`), `data_type` (`float32`) | `name`, `dimension` |
| `email_identities` | `name` (an email address or a domain) | `name` |
| `appconfig` | `name`, `description`, `environments`, `profiles` | `name` |
| `appconfig[].profiles` | `name`, `type` (`AWS.Freeform`, `AWS.AppConfig.FeatureFlags`), `content` (mapping or text), `content_type` | `name` |
| `schedules` | `name`, `group`, `expression`, `timezone`, `enabled`, `description`, `target`, `input`, `role` | `name`, `expression`, `target` |
| `schedules[].target` | one of `queue`, `function`, `topic` or `arn` | one of the four |
| `pipes` | `name`, `source`, `target`, `filter`, `enabled`, `description`, `role` | `name`, `source`, `target` |
| `pipes[].source`, `pipes[].target` | source: one of `queue`, `stream`, `table` or `arn`; target: one of `queue`, `function`, `topic`, `bus` or `arn` | one of them |
| `user_pools[].users` | `email`, one of `password` or `password_env`, `attributes` | `email` and one of the two |

## Validation

`awsemu seed validate`, `seed apply`, `start --seed` and `reset --seed` check the whole file **before** touching the emulator. Errors show the line and the field:

```
✗ seed.yaml:4  queues[0].visibilty_timeout: unknown field (did you mean 'visibility_timeout'?)
✗ seed.yaml:5  queues[1].name: duplicate name 'jobs' (also at queues[0])
✗ seed.yaml:9  tables[0].items[0].created: must be a number (the key type is N)
✗ seed.yaml:14  parameters[0].name: parameter names can't start with 'aws' or 'ssm' (AWS rule)
```

Among other things it checks: unknown fields (with a suggestion), types, duplicate names, that items have the table's key attributes with the right type, that the `from` and `items_from` files exist, that FIFO queues end in `.fifo`, that a queue isn't its own DLQ, and AWS's rule on parameter names.

If a `dlq`, a subscription, a trigger or a rule target points to something that isn't in the seed, that's a warning, not an error: it may already exist in the emulator.

With errors, `validate`, `apply`, `start --seed` and `reset --seed` exit with code 2 without doing anything (`reset` doesn't even stop the emulator).

## What `apply` does

`apply` is repeatable: it creates what's missing, updates what differs and leaves the rest alone. At the end it prints a table with the result for each resource:

```
kind       name           result     detail
bucket     photos         created    3 object(s) written
queue      jobs-dlq       created
queue      jobs           created    dlq → jobs-dlq
table      users          created    2 item(s) written
topic      orders         created    → sqs:jobs
secret     db/password    unchanged
parameter  /app/host      updated
✓ seed applied in 1.4s (5 created, 1 unchanged, 1 updated)
```

| Resource | If it doesn't exist | If it already exists |
| --- | --- | --- |
| Bucket | Creates it and uploads the objects | Uploads the seed's objects again (*updated*); doesn't delete other objects |
| Queue | Creates it | Adjusts attributes that differ; `fifo` can't be changed |
| DLQ | Sets the redrive policy | Changes it if it differs |
| Table | Creates it (on demand) and writes the items | Writes the items (the seed's overwrite those with the same key); **error** if the table's key is different |
| Topic | Creates it | Leaves it |
| Subscription | Creates it, with the queue policy or the Lambda permission | Adjusts `raw` and `filter` if they differ |
| Secret | Creates it | Stores a new version only if the value changed |
| Parameter | Creates it | Overwrites it only if the value or type changed |
| Stream | Creates it and waits until it's active | Changes the shard count or retention if they differ |
| Function | Packages the code, creates the function (with the role `awsemu-lambda-role`) and waits until it's active | Redeploys the code only if it changed (the package is reproducible, so it compares its SHA-256), and updates the settings that differ |
| Trigger | Gives the function's role the permissions Lambda needs to read the queue or stream (the emulator checks them, like AWS), then creates the event source mapping | Adjusts `batch_size` and `enabled` |
| State machine | Creates it (with the role `awsemu-sfn-role`) | Updates the definition if it differs; **error** if `express` changed (the type can't change) |
| Rule | Creates it (and its bus if missing) | Updates the pattern, schedule, state or description if they differ |
| Repository | Creates it with its scanning, tag mutability and lifecycle policy | Updates what the seed says and differs (never images) |
| Glue database, table | Creates it (a table as an external table over its `location`) | Updates the description, or the table's location, format, header, columns and partition keys, if they differ (never deletes, never data) |
| Certificate | Requests it (DNS validation) when no certificate has the domain | Nothing: it exists, `unchanged` |
| Hosted zone | Creates it (a private one in its VPC) and upserts its records | Upserts the records that differ (never deletes zones or records) |
| Alarm | Creates it (`PutMetricAlarm`) | Replaces it when any field differs |
| Delivery stream | Creates it, with the role `awsemu-firehose-role`, and waits for `ACTIVE` | Updates the S3 destination (bucket, prefix, buffering, compression, role) if it differs; **error** if the source changed or the destination isn't S3 |
| Schedule | Creates it (and its group if missing), with the role `awsemu-scheduler-role` | Updates the expression, time zone, state, description, input or target if they differ |
| Pipe | Creates it, with the role `awsemu-pipes-role` | Updates the target, role, state, description or filter if they differ; **error** if the source changed |
| Rule targets | Sets them, with the queue policy, the Lambda permission, or a role for Step Functions and Kinesis | Makes them match the seed: adds, changes, and removes the targets the seed no longer lists |

`apply` **never deletes** resources (only the targets of a rule the seed describes). To start from scratch, use `awsemu reset --seed seed.yaml`.

If a resource fails, `apply` carries on with the rest, marks it as `failed` with the reason and exits with code 1.

The order is: buckets, queues, tables, streams, secrets, parameters, KMS keys, ECR repositories, Glue databases and tables, ACM certificates, Route 53 zones, SES identities, AppConfig, functions, delivery streams, state machines, topics, rules, schedules, pipes, CloudWatch alarms, X-Ray sampling rules, S3 table buckets and S3 vector buckets, so everything a function, a subscription, a rule, a schedule or a pipe points at exists first.

## Export

```bash
awsemu seed export                          # to standard output
awsemu seed export -o seed.yaml
awsemu seed export -o seed.yaml --objects-dir seed-files     # also saves binary and large objects, and functions' code
awsemu seed export --no-secrets             # without secrets or SecureString parameters
awsemu seed export -s queues -s tables      # only some sections
```

Handy for building a scenario by hand (or with your application) and saving it for your tests.

- S3 text objects up to 64 KiB are stored inside the seed (`content`). Binary or larger ones are saved in `--objects-dir` and referenced with `from`; without that option they're skipped with a warning.
- Secrets and `SecureString` parameters are exported **in plain text**, and `awsemu` warns you when writing the file. Use `--no-secrets` if the seed goes into a repository.
- Only SQS and Lambda subscriptions are exported.
- Lambda functions are exported with `--objects-dir`, which receives their code as `functions/NAME.zip`. Without it they're skipped with a warning. Only SQS and Kinesis triggers are exported.
- State machine definitions are exported inline. Rules managed by AWS services are left out, and so are targets other than SQS, Lambda, SNS, Step Functions and Kinesis.

The exported file can be applied as-is; CI checks that exporting, restarting and applying leaves the emulator as it was.

## Import from a real account

To start locally from something close to your environment, `seed import` reads the **configuration** of a real AWS account and writes it as a seed:

```bash
awsemu seed import --profile dev --region eu-west-1 -o seed.yaml
awsemu seed import --profile dev -s queues -s tables       # only some sections
awsemu seed apply seed.yaml
```

| Section | What it reads | What it leaves out |
| --- | --- | --- |
| `buckets` | the names of the buckets in that Region | their objects |
| `queues` | FIFO, content dedup, visibility timeout, delay, dead-letter queue | messages |
| `tables` | name and key schema | items; secondary indexes (noted) |
| `topics` | names, SQS subscriptions to imported queues (raw, filter) | other subscriptions (noted) |
| `parameters` | `String` and `StringList` values | `SecureString` values: a placeholder |
| `secrets` | names and descriptions | values: a placeholder |
| `streams` | shards, retention | records |
| `state_machines` | definitions, with the account's ARNs rewritten to the emulator's account and Region | executions |
| `rules` | patterns, schedules, targets that are imported too | other targets (noted) |
| `functions` | — | everything: their code isn't read |
| `apis` | — | everything: definitions can hold secrets (integration headers, stage variables) |
| `user_pools` | — | everything: users are personal data and passwords can't be read |
| `kms_keys` | aliases, descriptions, key specs and usages, policies (when not the default) | key material: local keys are new; keys without an alias (noted) |
| `repositories` | names, scan on push, tag mutability, lifecycle policies (read-only) | images |
| `glue_databases` | databases and their csv, json and parquet tables (`GetDatabases`, `GetTables`: the catalog, read-only) | the data; tables of another kind (noted); partitions |
| `certificates` | requested certificates by domain, with their alternative names (`ListCertificates`: read-only) | imported certificates (private keys are never copied; noted) |
| `hosted_zones` | zones with their records (`ListHostedZones`, `ListResourceRecordSets`: read-only; a private zone with its VPC from the emulator, not from a real account) | apex NS and SOA, alias records (noted); private zones of a real account (noted) |
| `alarms` | metric alarms, actions as `topic` when the topic was imported too | composite, metric math and percentile alarms (noted); actions to other targets (noted) |
| `sampling_rules` | the rules (`GetSamplingRules`: read-only) | the `Default` rule; rules with attributes (noted); groups and traces |
| `table_buckets` | bucket, namespace and table names (`ListTableBuckets`, `ListNamespaces`, `ListTables`: read-only; the customer buckets) | table data and schemas; AWS-managed buckets |
| `vector_buckets` | bucket names and each index's dimension, distance and data type (`ListVectorBuckets`, `ListIndexes`, `GetIndex`: read-only) | the vectors |
| `email_identities` | the names (read-only: `ListIdentities`, `GetIdentityVerificationAttributes`) | nothing: locally they verify themselves |
| `appconfig` | applications, environments and hosted profiles, **with their content** (the latest version; feature flags without timestamps) | profiles whose configuration isn't hosted (S3, SSM, noted); older versions, deployments |
| `delivery_streams` | S3 destinations (bucket, prefix, buffering, compression, Kinesis source) whose bucket and source were imported too | the others (noted); roles |
| `schedules`, `pipes` | those whose target (and source) was imported too | the others (noted); roles |

How it's kept read-only and away from the wrong account:

- It needs `--profile`, and uses only that profile: never the default credentials, the `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` variables or the emulator's keys.
- It ignores `AWS_ENDPOINT_URL` and endpoints in your AWS config, so it talks to AWS and only AWS.
- Every call goes through a check that runs before anything is sent: only `Describe*`, `List*`, `Get*` and `Head*` operations pass, and not those that return data or secrets (`GetSecretValue`, `GetObject`, `GetItem`, `Query`, `Scan`, `ReceiveMessage`, `GetParameter(s)` with decryption…). Anything else raises an error instead of reaching AWS.
- It says which account, identity and Region it's about to read and asks first (`--yes` to skip, needed without a terminal).

Secrets and `SecureString` parameters get the value `change-me (awsemu seed import doesn't read secret values)`: set test values in the seed before you share it. The seed has your resource names and configuration, so treat it like the rest of your infrastructure code.

## Snapshots

A snapshot saves **everything** in the emulator, so you can come back to it later. It's a seed export of every section, with the files it needs (S3 objects that don't fit in the seed, Lambda code) and a little metadata. The emulator has no snapshots of its own: its state lives in memory.

```bash
awsemu snapshot save checkout-ready      # everything there now
awsemu snapshot ls                       # name, when, emulator version, contents
awsemu snapshot restore checkout-ready   # empty the emulator (a restart) and recreate it
awsemu snapshot restore checkout-ready --no-reset   # apply it on top instead
awsemu snapshot rm checkout-ready
```

- Snapshots live in `~/.aws/emulator-cli/snapshots/NAME/` (`seed.yaml`, `files/`, `snapshot.json`). `--dir DIR` keeps them elsewhere, for example in your repository to share a scenario with the team.
- They may contain secret values in plain text (awsemu warns you). `--no-secrets` leaves them out, as `seed export` does.
- `save` checks the result is a valid seed and never leaves a half-written snapshot behind; `--force` replaces one with the same name.
- `restore` warns when the snapshot was saved with another emulator version.
- What a seed can't describe isn't in a snapshot either: messages waiting in queues, Kinesis records, executions, and resources of services without a seed section.

## In tests and CI

```bash
awsemu start --seed tests/seed.yaml --idle-timeout 900
awsemu exec -- pytest tests/integration
awsemu reset --seed tests/seed.yaml          # clean state between suites
awsemu exec -- pytest tests/other-suite
awsemu stop
```

More in [Testing and CI](testing.md).
