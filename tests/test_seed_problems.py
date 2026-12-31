# ruff: noqa: E501  (the seed snippets are one-liners, easier to read next to their problems)
"""Every validation problem of a seed, with the line and the path it is reported at.

Found by mutation testing: the other seed tests only look for a piece of the message, so a wrong
line, a wrong path or a reworded message went unnoticed.
"""

from pathlib import Path

import pytest

from awsemu import seed, seed_validate
from awsemu.seed_schema import Seed

ERRORS = [
    (
        "",
        ["seed.yaml  the file is empty"],
    ),
    (
        "- a\n",
        ["seed.yaml:1  the top level must be a mapping (version, buckets, queues, ...)"],
    ),
    (
        "version: 1.0\n",
        ["seed.yaml:1  version: unsupported version 1.0 (this awsemu reads version 1)"],
    ),
    (
        "version: true\n",
        ["seed.yaml:1  version: unsupported version True (this awsemu reads version 1)"],
    ),
    (
        "version: 2\nzzz: 1\n",
        [
            "seed.yaml:1  version: unsupported version 2 (this awsemu reads version 1)",
            "seed.yaml:2  zzz: unknown field (allowed: acm_pca_certificate_authorities, alarms, amazon_mq_brokers, amplify_apps, apis, appconfig, application_auto_scaling_scalable_targets, appsync_apis, aurora_dsql_clusters, autoscaling_groups, backup_vaults, batch_job_queues, bedrock_agentcore_agent_runtimes, bedrock_data_automation_projects, buckets, budgets_budgets, certificates, cloudfront_distributions, codeartifact_domains, codeartifact_repositories, codebuild_projects, codecommit_repositories, codeconnections_connections, codedeploy_applications, codedeploy_deployment_groups, codepipeline_pipelines, comprehend_entity_recognizers, config_configuration_recorders, dax_clusters, delivery_streams, detective_graphs, directory_service_directories, dlm_policies, documentdb_elastic_clusters, ebs_snapshots, ec2_security_groups, ec2_subnets, ec2_vpcs, ecr_public_repositories, efs_file_systems, eks_clusters, elasticbeanstalk_applications, elasticbeanstalk_environments, elbv2_load_balancers, elbv2_target_groups, email_identities, emr_clusters, end_user_messaging_origination_numbers, eventbridge_v2_event_buses, functions, glue_databases, greengrass_v2_core_devices, guardduty_detectors, hosted_zones, iam_access_analyzers, iam_roles_anywhere_profiles, imagebuilder_pipelines, iot_sitewise_assets, iot_things, iot_twinmaker_workspaces, keyspaces_keyspaces, kinesis_video_streams, kms_keys, lex_bots, lightsail_instances, location_service_place_indexes, managed_flink_applications, memorydb_clusters, mwaa_environments, neptune_graphs, network_firewall_firewalls, organizations_accounts, parameters, personalize_runtime_campaigns, pipes, polly_voices, private_ca_certificate_authorities, queues, redshift_clusters, rekognition_collections, repositories, resource_explorer_indexes, route53resolver_endpoints, route53resolver_rules, rules, rum_app_monitors, sagemaker_notebooks, sagemaker_runtime_endpoints, sampling_rules, schedules, secrets, securityhub_hub, serverless_application_repository_applications, servicediscovery_instances, servicediscovery_namespaces, servicediscovery_services, signer_signing_profiles, sso_admin_instances, state_machines, streams, swf_domains, synthetics_canaries, table_buckets, tables, topics, transcribe_transcription_jobs, transfer_family_servers, translate_terminologies, user_pools, vector_buckets, verifiedpermissions_policies, verifiedpermissions_policy_stores, version, wafv2_web_acls)",
        ],
    ),
    (
        "queues: nope\ntables: 5\nbuckets:\nsecrets: null\n",
        ["seed.yaml:1  queues: must be a list", "seed.yaml:2  tables: must be a list"],
    ),
    (
        "queues:\n  - nope\n  - {name: q, fifo: true}\n",
        [
            "seed.yaml:2  queues[0]: each entry must be a mapping with a 'name'",
            "seed.yaml:3  queues[1].name: FIFO queue names must end with '.fifo'",
        ],
    ),
    (
        "buckets:\n  - {objects: []}\n  - {name: ''}\n  - {name: 5}\n  - {name: a}\n  - {name: a}\n",
        [
            "seed.yaml:2  buckets[0]: a non-empty 'name' is required",
            "seed.yaml:3  buckets[1].name: a non-empty 'name' is required",
            "seed.yaml:4  buckets[2].name: a non-empty 'name' is required",
            "seed.yaml:6  buckets[4].name: duplicate name 'a' (also at buckets[3])",
        ],
    ),
    (
        "buckets:\n  - name: b\n    objects: 5\n",
        ["seed.yaml:3  buckets[0].objects: must be a list"],
    ),
    (
        "buckets:\n  - name: b\n    objects:\n      - nope\n      - {content: x, color: red}\n      - {key: 5, json: {}}\n      - {key: k, content: x, json: {}}\n",
        [
            "seed.yaml:4  buckets[0].objects[0]: each object must be a mapping with 'key'",
            "seed.yaml:5  buckets[0].objects[1].color: unknown field (allowed: content, from, json, key)",
            "seed.yaml:5  buckets[0].objects[1]: 'key' is required",
            "seed.yaml:6  buckets[0].objects[2]: 'key' is required",
            "seed.yaml:7  buckets[0].objects[3]: give exactly one of 'content', 'json' or 'from'",
        ],
    ),
    (
        "buckets:\n  - name: b\n    objects:\n      - {key: a, content: 5}\n      - {key: b, from: 5}\n      - {key: c, from: nope.txt}\n      - {key: d, from: f.txt}\n      - {key: e, from: d}\n",
        [
            "seed.yaml:4  buckets[0].objects[0].content: must be text (use 'json' for structured data)",
            "seed.yaml:5  buckets[0].objects[1].from: must be a path",
            "seed.yaml:6  buckets[0].objects[2].from: 'nope.txt' not found (relative to the seed file)",
        ],
    ),
    (
        "queues:\n  - {name: q, visibility_timeout: x, delay: true, max_receive: 1.5, fifo: 1, content_dedup: x}\n",
        [
            "seed.yaml:2  queues[0].visibility_timeout: must be a whole number",
            "seed.yaml:2  queues[0].delay: must be a whole number",
            "seed.yaml:2  queues[0].max_receive: must be a whole number",
            "seed.yaml:2  queues[0].fifo: must be true or false",
            "seed.yaml:2  queues[0].content_dedup: must be true or false",
            "seed.yaml:2  queues[0].name: FIFO queue names must end with '.fifo'",
            "seed.yaml:2  queues[0].max_receive: only makes sense with 'dlq'",
        ],
    ),
    (
        "queues:\n  - {name: q.fifo, fifo: true}\n  - {name: r, fifo: false}\n  - {name: s, fifo: true}\n",
        ["seed.yaml:4  queues[2].name: FIFO queue names must end with '.fifo'"],
    ),
    (
        "queues:\n  - {name: a, dlq: 5}\n  - {name: b, dlq: ''}\n  - {name: c, dlq: c}\n  - {name: d, dlq: a, max_receive: 2}\n  - {name: e, max_receive: 2}\n",
        [
            "seed.yaml:2  queues[0].dlq: must be a queue name",
            "seed.yaml:3  queues[1].dlq: must be a queue name",
            "seed.yaml:4  queues[2].dlq: a queue can't be its own dead-letter queue",
            "seed.yaml:6  queues[4].max_receive: only makes sense with 'dlq'",
        ],
    ),
    (
        "tables:\n  - {name: t}\n  - {name: u, pk: 5}\n  - {name: v, pk: 'id:X'}\n  - {name: w, pk: id, sk: 'x:Q'}\n  - {name: x, pk: id, sk: 5}\n  - {name: y, pk: ':S'}\n  - {name: z, pk: 'id:b'}\n",
        [
            "seed.yaml:2  tables[0]: 'pk' is required: NAME or NAME:S|N|B",
            "seed.yaml:3  tables[1].pk: 'pk' is required: NAME or NAME:S|N|B",
            "seed.yaml:4  tables[2].pk: 'pk' is required: NAME or NAME:S|N|B",
            "seed.yaml:5  tables[3].sk: must be NAME or NAME:S|N|B",
            "seed.yaml:6  tables[4].sk: must be NAME or NAME:S|N|B",
            "seed.yaml:7  tables[5].pk: 'pk' is required: NAME or NAME:S|N|B",
        ],
    ),
    (
        "tables:\n  - {name: t, pk: id, items: 5}\n  - {name: u, pk: id, items: [nope, {id: a}, {x: 1}]}\n",
        [
            "seed.yaml:2  tables[0].items: must be a list of objects",
            "seed.yaml:3  tables[1].items[0]: each item must be an object",
            "seed.yaml:3  tables[1].items[2]: missing key attribute 'id'",
        ],
    ),
    (
        "tables:\n  - {name: t, pk: 'id:N', sk: 'sk:S', items: [{id: 1, sk: a}, {id: x, sk: 1}, {id: true, sk: b}, {id: 2.5, sk: c}, {id: 3}]}\n",
        [
            "seed.yaml:2  tables[0].items[1].id: must be a number (the key type is N)",
            "seed.yaml:2  tables[0].items[1].sk: must be text (the key type is S)",
            "seed.yaml:2  tables[0].items[2].id: must be a number (the key type is N)",
            "seed.yaml:2  tables[0].items[4]: missing key attribute 'sk'",
        ],
    ),
    (
        "tables:\n  - {name: t, pk: 'id:B', sk: sk, items: [{id: 1, sk: 2}]}\n",
        ["seed.yaml:2  tables[0].items[0].sk: must be text (the key type is S)"],
    ),
    (
        "tables:\n  - {name: t, pk: id, items_from: 5}\n  - {name: u, pk: id, items_from: nope.json}\n  - {name: v, pk: id, items_from: f.txt}\n  - {name: w, pk: id, items_from: d}\n",
        [
            "seed.yaml:2  tables[0].items_from: must be a path",
            "seed.yaml:3  tables[1].items_from: 'nope.json' not found (relative to the seed file)",
            "seed.yaml:5  tables[3].items_from: 'd' not found (relative to the seed file)",
        ],
    ),
    (
        "topics:\n  - {name: t, fifo: 1}\n  - {name: u, fifo: true}\n  - {name: v.fifo, fifo: true}\n  - {name: w, subscriptions: 5}\n",
        [
            "seed.yaml:2  topics[0].fifo: must be true or false",
            "seed.yaml:2  topics[0].name: FIFO topic names must end with '.fifo'",
            "seed.yaml:3  topics[1].name: FIFO topic names must end with '.fifo'",
            "seed.yaml:5  topics[3].subscriptions: must be a list",
        ],
    ),
    (
        "topics:\n  - name: t\n    subscriptions:\n      - nope\n      - {color: red, sqs: a}\n      - {sqs: a, lambda: f}\n      - {raw: x, filter: y}\n      - {sqs: 5}\n      - {lambda: f}\n",
        [
            "seed.yaml:4  topics[0].subscriptions[0]: each subscription must be a mapping",
            "seed.yaml:5  topics[0].subscriptions[1].color: unknown field (allowed: filter, lambda, raw, sqs)",
            "seed.yaml:6  topics[0].subscriptions[2]: give exactly one of 'sqs' or 'lambda'",
            "seed.yaml:7  topics[0].subscriptions[3]: give exactly one of 'sqs' or 'lambda'",
            "seed.yaml:7  topics[0].subscriptions[3].raw: must be true or false",
            "seed.yaml:7  topics[0].subscriptions[3].filter: must be a mapping (an SNS filter policy)",
        ],
    ),
    (
        "secrets:\n  - {name: s}\n  - {name: t, value: null}\n  - {name: u, value: 2020-01-01}\n  - {name: v, value: 5, description: 7}\n  - {name: w, value: false}\n  - {name: x, value: []}\n",
        [
            "seed.yaml:2  secrets[0]: 'value' is required (text, or a mapping/list stored as JSON)",
            "seed.yaml:3  secrets[1]: 'value' is required (text, or a mapping/list stored as JSON)",
            "seed.yaml:4  secrets[2].value: must be text, a mapping or a list",
            "seed.yaml:5  secrets[3].description: must be text",
        ],
    ),
    (
        "parameters:\n  - {name: /aws/x, value: 1}\n  - {name: /SSM/y, value: 1}\n  - {name: awsx, value: 1}\n  - {name: /ok, value: 1}\n  - {name: p}\n  - {name: q, value: null}\n  - {name: r, value: {a: 1}}\n  - {name: s, value: true}\n  - {name: t, value: a, type: Bad}\n  - {name: u, value: [a], type: String}\n  - {name: v, value: [a]}\n  - {name: w, value: [a], type: StringList, description: 1}\n  - {name: x, value: a, type: SecureString}\n",
        [
            "seed.yaml:2  parameters[0].name: parameter names can't start with 'aws' or 'ssm' (AWS rule)",
            "seed.yaml:3  parameters[1].name: parameter names can't start with 'aws' or 'ssm' (AWS rule)",
            "seed.yaml:4  parameters[2].name: parameter names can't start with 'aws' or 'ssm' (AWS rule)",
            "seed.yaml:6  parameters[4]: 'value' is required",
            "seed.yaml:7  parameters[5]: 'value' is required",
            "seed.yaml:8  parameters[6].value: must be text, a number or a list (for StringList)",
            "seed.yaml:9  parameters[7].value: must be text, a number or a list (for StringList)",
            "seed.yaml:10  parameters[8].type: must be one of String, SecureString, StringList",
            "seed.yaml:11  parameters[9].value: a list value needs type StringList",
            "seed.yaml:13  parameters[11].description: must be text",
        ],
    ),
    (
        "streams:\n  - {name: a, shards: true}\n  - {name: b, shards: 0}\n  - {name: c, shards: 1}\n  - {name: d, shards: 500}\n  - {name: e, shards: 501}\n  - {name: f, retention_hours: x}\n  - {name: g, retention_hours: 23}\n  - {name: h, retention_hours: 24}\n  - {name: i, retention_hours: 8760}\n  - {name: j, retention_hours: 8761}\n",
        [
            "seed.yaml:2  streams[0].shards: must be a whole number",
            "seed.yaml:3  streams[1].shards: must be between 1 and 500",
            "seed.yaml:6  streams[4].shards: must be between 1 and 500",
            "seed.yaml:7  streams[5].retention_hours: must be a whole number",
            "seed.yaml:8  streams[6].retention_hours: must be between 24 and 8760 (AWS limits)",
            "seed.yaml:11  streams[9].retention_hours: must be between 24 and 8760 (AWS limits)",
        ],
    ),
    (
        "functions:\n  - {name: f1}\n  - {name: f2, code: 5}\n  - {name: f3, code: nope}\n  - {name: f4, code: f.txt}\n  - {name: f5, code: d}\n",
        [
            "seed.yaml:2  functions[0]: 'code' is required: a folder, a file or a .zip",
            "seed.yaml:3  functions[1].code: 'code' is required: a folder, a file or a .zip",
            "seed.yaml:4  functions[2].code: 'nope' not found (relative to the seed file)",
        ],
    ),
    (
        "functions:\n  - {name: f, code: d, handler: 1, runtime: 2, description: 3, env: 5}\n  - {name: g, code: d, env: {A: [1], B: null, C: {x: 1}, D: 5, E: x}}\n",
        [
            "seed.yaml:2  functions[0].handler: must be text",
            "seed.yaml:2  functions[0].runtime: must be text",
            "seed.yaml:2  functions[0].description: must be text",
            "seed.yaml:2  functions[0].env: must be a mapping of names to values",
            "seed.yaml:3  functions[1].env.A: must be text or a number",
            "seed.yaml:3  functions[1].env.B: must be text or a number",
            "seed.yaml:3  functions[1].env.C: must be text or a number",
        ],
    ),
    (
        "functions:\n  - {name: a, code: d, timeout: true}\n  - {name: b, code: d, timeout: 0}\n  - {name: c, code: d, timeout: 1}\n  - {name: d, code: d, timeout: 900}\n  - {name: e, code: d, timeout: 901}\n  - {name: f, code: d, memory: x}\n  - {name: g, code: d, memory: 127}\n  - {name: h, code: d, memory: 128}\n  - {name: i, code: d, memory: 10240}\n  - {name: j, code: d, memory: 10241}\n",
        [
            "seed.yaml:2  functions[0].timeout: must be a whole number of seconds",
            "seed.yaml:3  functions[1].timeout: must be between 1 and 900 seconds",
            "seed.yaml:6  functions[4].timeout: must be between 1 and 900 seconds",
            "seed.yaml:7  functions[5].memory: must be a whole number of MB",
            "seed.yaml:8  functions[6].memory: must be between 128 and 10240 MB",
            "seed.yaml:11  functions[9].memory: must be between 128 and 10240 MB",
        ],
    ),
    (
        "queues:\n  - {name: q}\nstreams:\n  - {name: s}\nfunctions:\n  - name: f\n    code: d\n    triggers: 5\n  - name: g\n    code: d\n    triggers:\n      - nope\n      - {color: red, sqs: q}\n      - {sqs: q, kinesis: s}\n      - {}\n      - {sqs: missing, batch_size: x, enabled: y}\n      - {kinesis: nostream, starting_position: LATEST}\n      - {kinesis: s, starting_position: NEWEST}\n      - {sqs: q, starting_position: LATEST}\n      - {kinesis: s, starting_position: TRIM_HORIZON, batch_size: 5, enabled: false}\n",
        [
            "seed.yaml:8  functions[0].triggers: must be a list",
            "seed.yaml:12  functions[1].triggers[0]: each trigger must be a mapping",
            "seed.yaml:13  functions[1].triggers[1].color: unknown field (allowed: batch_size, enabled, "
            "kinesis, sqs, starting_position)",
            "seed.yaml:14  functions[1].triggers[2]: give exactly one of 'sqs' or 'kinesis'",
            "seed.yaml:15  functions[1].triggers[3]: give exactly one of 'sqs' or 'kinesis'",
            "seed.yaml:16  functions[1].triggers[4].batch_size: must be a whole number",
            "seed.yaml:16  functions[1].triggers[4].enabled: must be true or false",
            "seed.yaml:18  functions[1].triggers[6].starting_position: must be one of TRIM_HORIZON, LATEST",
            "seed.yaml:19  functions[1].triggers[7].starting_position: only applies to Kinesis triggers",
        ],
    ),
    (
        "state_machines:\n  - {name: a}\n  - {name: b, definition: nope.json}\n  - {name: c, definition: f.txt}\n  - {name: d, definition: {States: {}}}\n  - {name: e, definition: {StartAt: x}}\n  - {name: f, definition: {StartAt: x, States: {}}, express: 1}\n  - {name: g, definition: 5}\n",
        [
            "seed.yaml:2  state_machines[0]: 'definition' is required: a file (.json/.yaml) or the definition itself",
            "seed.yaml:3  state_machines[1].definition: 'nope.json' not found (relative to the seed file)",
            "seed.yaml:5  state_machines[3].definition: an inline definition needs 'StartAt' and 'States'",
            "seed.yaml:6  state_machines[4].definition: an inline definition needs 'StartAt' and 'States'",
            "seed.yaml:7  state_machines[5].express: must be true or false",
            "seed.yaml:8  state_machines[6].definition: an inline definition needs 'StartAt' and 'States'",
        ],
    ),
    (
        "apis:\n  - {name: a}\n  - {name: b, function: f, openapi: f.txt}\n  - {name: c, function: 5}\n  - {name: d, openapi: nope.yaml}\n  - {name: e, openapi: 5}\n  - {name: g, function: f, type: rest}\n",
        [
            "seed.yaml:2  apis[0]: give exactly one of 'function' or 'openapi'",
            "seed.yaml:3  apis[1]: give exactly one of 'function' or 'openapi'",
            "seed.yaml:4  apis[2].function: must be a function name",
            "seed.yaml:5  apis[3].openapi: 'nope.yaml' not found (relative to the seed file)",
            "seed.yaml:6  apis[4].openapi: must be a path (YAML or JSON)",
            "seed.yaml:7  apis[5].type: only applies with 'openapi'",
        ],
    ),
    (
        "apis:\n  - {name: a, openapi: f.txt, type: soap}\n  - {name: b, openapi: f.txt, type: http, stage: dev}\n  - {name: c, openapi: f.txt, type: rest, stage: 5}\n  - {name: d, openapi: f.txt, type: rest, stage: prod}\n  - {name: e, openapi: d}\n",
        [
            "seed.yaml:2  apis[0].type: must be one of rest, http",
            "seed.yaml:3  apis[1].stage: only applies to type: rest (HTTP APIs get the $default stage)",
            "seed.yaml:4  apis[2].stage: must be text",
            "seed.yaml:6  apis[4].openapi: 'd' not found (relative to the seed file)",
        ],
    ),
    (
        "user_pools:\n  - {name: a, clients: [], identity_pool: yes-please}\n  - {name: b, clients: [web, web, 5], users: nope}\n  - {name: c, users: [x, {password: p}, {email: nope, password: p}]}\n",
        [
            "seed.yaml:2  user_pools[0].clients: can't be empty (leave it out for one client, 'app')",
            "seed.yaml:2  user_pools[0].identity_pool: must be true or false",
            "seed.yaml:3  user_pools[1].clients[1]: duplicate client 'web'",
            "seed.yaml:3  user_pools[1].clients[2]: must be a client name",
            "seed.yaml:3  user_pools[1].users: must be a list",
            "seed.yaml:4  user_pools[2].users[0]: each user must be a mapping with an 'email'",
            "seed.yaml:4  user_pools[2].users[1]: 'email' is required: an address like ana@example.com",
            "seed.yaml:4  user_pools[2].users[2].email: must be an address like ana@example.com",
        ],
    ),
    (
        "user_pools:\n  - name: a\n    users:\n      - {email: a@b.co, password: p, password_env: P}\n      - {email: c@b.co}\n      - {email: d@b.co, password: ''}\n      - {email: e@b.co, password_env: 'not valid'}\n      - {email: a@b.co, password: p}\n      - {email: f@b.co, password: p, attributes: {email: x, name: [1], age: 3, nick: n}}\n      - {email: g@b.co, password: p, attributes: 5, pass: x}\n",
        [
            "seed.yaml:4  user_pools[0].users[0]: give exactly one of 'password' or 'password_env'",
            "seed.yaml:5  user_pools[0].users[1]: give exactly one of 'password' or 'password_env'",
            "seed.yaml:6  user_pools[0].users[2].password: must be text",
            "seed.yaml:7  user_pools[0].users[3].password_env: must be an environment variable name, like SHOP_ANA_PASSWORD",
            "seed.yaml:8  user_pools[0].users[4].email: duplicate user 'a@b.co' (also at user_pools[0].users[0])",
            "seed.yaml:9  user_pools[0].users[5].attributes.email: set by awsemu: give the address as 'email'",
            "seed.yaml:9  user_pools[0].users[5].attributes.name: must be text or a number",
            "seed.yaml:10  user_pools[0].users[6].pass: unknown field (did you mean 'password'?)",
            "seed.yaml:10  user_pools[0].users[6].attributes: must be a mapping of names to values",
        ],
    ),
    (
        "rules:\n  - {name: a}\n  - {name: b, pattern: {x: [1]}, schedule: 'rate(1 minute)'}\n  - {name: c, pattern: 5}\n  - {name: d, schedule: 5}\n  - {name: e, schedule: 'cron(0 12 * * ? *)'}\n  - {name: f, schedule: 'rate(5 minutes)', bus: 1, description: 2, enabled: 3}\n  - {name: g, schedule: later}\n",
        [
            "seed.yaml:2  rules[0]: give exactly one of 'pattern' or 'schedule'",
            "seed.yaml:3  rules[1]: give exactly one of 'pattern' or 'schedule'",
            "seed.yaml:4  rules[2].pattern: must be a mapping (an EventBridge event pattern)",
            "seed.yaml:5  rules[3].schedule: must be text, like 'rate(5 minutes)' or 'cron(0 12 * * ? *)'",
            "seed.yaml:7  rules[5].bus: must be text",
            "seed.yaml:7  rules[5].description: must be text",
            "seed.yaml:7  rules[5].enabled: must be true or false",
            "seed.yaml:8  rules[6].schedule: must look like 'rate(5 minutes)' or 'cron(0 12 * * ? *)'",
        ],
    ),
    (
        "rules:\n  - name: r\n    schedule: 'rate(1 minute)'\n    targets:\n      - {sqs: a}\n      - {lambda: b}\n      - {sns: c}\n      - {stepfunctions: d}\n      - {kinesis: e}\n      - {sqs: a, lambda: b, input: x}\n      - nope\n      - {color: red}\n  - name: s\n    schedule: 'rate(1 minute)'\n    targets: 5\n  - name: t\n    schedule: 'rate(1 minute)'\n    targets: [{sqs: a}, {sqs: a}, {sqs: a}, {sqs: a}, {sqs: a}]\n",
        [
            "seed.yaml:4  rules[0].targets: a rule can have at most 5 targets (AWS limit)",
            "seed.yaml:10  rules[0].targets[5]: give exactly one of sqs, lambda, sns, stepfunctions, kinesis",
            "seed.yaml:11  rules[0].targets[6]: each target must be a mapping",
            "seed.yaml:12  rules[0].targets[7].color: unknown field (allowed: input, kinesis, lambda, sns, "
            "sqs, stepfunctions)",
            "seed.yaml:12  rules[0].targets[7]: give exactly one of sqs, lambda, sns, stepfunctions, kinesis",
            "seed.yaml:15  rules[1].targets: must be a list",
        ],
    ),
    (
        "certificates:\n  - {domain: a.com}\n  - {domain: a.com, validation: EMAIL}\n  - {alternative_names: [x]}\n",
        [
            "seed.yaml:3  certificates[1].domain: duplicate domain 'a.com' (also at certificates[0])",
            "seed.yaml:3  certificates[1].validation: must be DNS",
            "seed.yaml:4  certificates[2]: a non-empty 'domain' is required",
        ],
    ),
    (
        "hosted_zones:\n  - {name: a.com, private: true}\n  - {name: a.com, vpc: v}\n  - {name: b.com, records: [{name: x, type: SOA, values: []}, {name: y, type: A, ttl: -1, values: [1]}]}\n",
        [
            "seed.yaml:2  hosted_zones[0]: a private zone needs 'vpc: VPC_ID' (Route 53 refuses it without a VPC)",
            "seed.yaml:3  hosted_zones[1].vpc: only a private zone has a VPC ('private: true')",
            "seed.yaml:4  hosted_zones[2].records[0].type: must be one of A, AAAA, CAA, CNAME, MX, NAPTR, NS, PTR, SPF, SRV, TXT",
            "seed.yaml:4  hosted_zones[2].records[0].values: 'values' is required: a list of texts",
            "seed.yaml:4  hosted_zones[2].records[1].ttl: must not be negative",
            "seed.yaml:4  hosted_zones[2].records[1].values: 'values' is required: a list of texts",
        ],
    ),
    (
        "alarms:\n  - {name: a, namespace: N, metric: M, threshold: high, comparison: Nope, period: 90, evaluation_periods: 0, statistic: p99, actions: [{topic: t}, {queue: q}]}\n  - {name: b}\n",
        [
            "seed.yaml:2  alarms[0].statistic: must be one of Average, Sum, Minimum, Maximum, SampleCount",
            "seed.yaml:2  alarms[0].comparison: must be one of GreaterThanOrEqualToThreshold, GreaterThanThreshold, LessThanThreshold, LessThanOrEqualToThreshold",
            "seed.yaml:2  alarms[0].period: must be 1, 5, 10, 20 or 30, or a multiple of 60 (seconds)",
            "seed.yaml:2  alarms[0].evaluation_periods: must be at least 1",
            "seed.yaml:2  alarms[0].threshold: must be a number",
            "seed.yaml:2  alarms[0].actions[1]: give exactly one of topic, arn",
            "seed.yaml:3  alarms[1]: 'namespace' is required",
            "seed.yaml:3  alarms[1]: 'metric' is required",
            "seed.yaml:3  alarms[1]: 'comparison' is required: must be one of GreaterThanOrEqualToThreshold, GreaterThanThreshold, LessThanThreshold, LessThanOrEqualToThreshold",
            "seed.yaml:3  alarms[1]: 'threshold' is required (a number)",
        ],
    ),
]

WARNINGS = [
    (
        "functions:\n  - {name: f, code: d}\napis:\n  - {name: here, function: f}\n  - {name: gone, function: missing}\n  - {name: spec, openapi: f.txt}\n",
        ["apis[1].function: 'missing' isn't in this seed; it must already exist when you apply it"],
    ),
    (
        "queues:\n  - {name: a, dlq: gone}\n",
        ["queues[0].dlq: 'gone' isn't in this seed; it must already exist when you apply it"],
    ),
    (
        "queues:\n  - {name: q}\nstreams:\n  - {name: s}\nfunctions:\n  - name: f\n    code: d\n    triggers:\n      - {sqs: missing}\n      - {kinesis: nostream, starting_position: LATEST}\n      - {sqs: q}\n      - {kinesis: s, starting_position: TRIM_HORIZON, batch_size: 5, enabled: false}\n",
        [
            "functions[0].triggers[0].sqs: 'missing' isn't in this seed; it must already exist when you apply it",
            "functions[0].triggers[1].kinesis: 'nostream' isn't in this seed; it must already exist when you apply it",
        ],
    ),
    (
        "rules:\n  - name: r\n    schedule: 'rate(1 minute)'\n    targets:\n      - {sqs: a}\n      - {lambda: b}\n      - {sns: c}\n      - {stepfunctions: d}\n      - {kinesis: e}\n",
        [
            "rules[0].targets[0].sqs: 'a' isn't in this seed; it must already exist when you apply it",
            "rules[0].targets[1].lambda: 'b' isn't in this seed; it must already exist when you apply it",
            "rules[0].targets[2].sns: 'c' isn't in this seed; it must already exist when you apply it",
            "rules[0].targets[3].stepfunctions: 'd' isn't in this seed; it must already exist when you apply it",
            "rules[0].targets[4].kinesis: 'e' isn't in this seed; it must already exist when you apply it",
        ],
    ),
    (
        "topics:\n  - name: known\n  - {name: u}\nrules:\n  - name: r\n    schedule: 'rate(1 minute)'\n    targets: [{sns: known}, {sns: other}, {sns: 5}]\n",
        ["rules[0].targets[1].sns: 'other' isn't in this seed; it must already exist when you apply it"],
    ),
    (
        "queues:\n  - {name: a}\ntopics:\n  - name: t\n    subscriptions:\n      - {sqs: a}\n      - {sqs: missing}\n",
        ["topics[0].subscriptions[1].sqs: 'missing' isn't in this seed; it must already exist when you apply it"],
    ),
    (
        "queues:\n  - {name: q}\nfunctions:\n  - {name: fn, code: d}\ntopics:\n  - {name: tp}\nstreams:\n  - {name: st}\nstate_machines:\n  - {name: sm, definition: {StartAt: x, States: {}}}\nrules:\n  - name: r\n    schedule: 'rate(1 minute)'\n    targets:\n      - {sqs: q}\n      - {lambda: fn}\n      - {sns: tp}\n      - {stepfunctions: sm}\n      - {kinesis: st}\n",
        [],
    ),
]


@pytest.fixture
def base(tmp_path):
    (tmp_path / "f.txt").write_text("x")
    (tmp_path / "d").mkdir()
    return tmp_path


def problems(text, base):
    with pytest.raises(seed.SeedError) as info:
        seed.load_text(text, "seed.yaml", base)
    return [p.format("seed.yaml") for p in info.value.problems]


@pytest.mark.parametrize("text, expected", ERRORS)
def test_every_validation_problem_with_its_line_and_path(base, text, expected):
    assert problems(text, base) == expected


@pytest.mark.parametrize("text, expected", WARNINGS)
def test_references_outside_the_seed_warn_with_their_path(base, text, expected):
    assert seed.load_text(text, "seed.yaml", base).warnings == expected


def test_duplicate_names_say_where_the_first_one_is(base):
    sections = {
        "tables": "{name: x, pk: id}",
        "topics": "{name: x}",
        "secrets": "{name: x, value: v}",
        "parameters": "{name: x, value: v}",
        "streams": "{name: x}",
        "functions": "{name: x, code: d}",
        "state_machines": "{name: x, definition: {StartAt: a, States: {}}}",
        "rules": "{name: x, schedule: 'rate(1 minute)'}",
        "apis": "{name: x, function: f}",
        "user_pools": "{name: x}",
    }
    for section, entry in sections.items():
        text = f"{section}:\n  - {entry}\n  - {entry}\n"
        assert problems(text, base) == [f"seed.yaml:3  {section}[1].name: duplicate name 'x' (also at {section}[0])"]


def test_odd_entries_do_not_stop_the_rest_from_being_checked(base):
    assert problems("topics:\n  - nope\n  - {name: t, fifo: true}\n", base) == [
        "seed.yaml:2  topics[0]: each entry must be a mapping with a 'name'",
        "seed.yaml:3  topics[1].name: FIFO topic names must end with '.fifo'",
    ]
    assert problems("state_machines:\n  - {name: d, definition: d}\n", base) == [
        "seed.yaml:2  state_machines[0].definition: 'd' not found (relative to the seed file)"
    ]
    assert problems('buckets:\n  - name: b\n    objects:\n      - {key: k, from: "a\\0b"}\n', base) == [
        "seed.yaml:4  buckets[0].objects[0].from: 'a\x00b' not found (relative to the seed file)"
    ]


def test_problems_without_a_line_in_the_file():
    seed_ = Seed({}, Path("."))
    out = seed_validate._validate({"zzz": 1}, {}, seed_)
    assert [(p.line, p.path) for p in out] == [(None, "zzz")]
    assert [(p.line, p.path) for p in seed_validate._validate(None, {}, seed_)] == [(None, "")]
    assert [(p.line, p.path) for p in seed_validate._validate([], {}, seed_)] == [(1, "")]
    v = seed_validate._V({("a",): 3})
    v.add(("a", "b", "c", "d"), "m")
    v.add(("x",), "m")
    assert [p.line for p in v.problems] == [3, None]
