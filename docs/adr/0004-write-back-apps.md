# 0004. Apps that write back

Accepted, 21 December 2026

## Context

Most lakehouse stacks stop at dashboards. Teams then build their data apps somewhere else, with a
second login and a second deployment.

## Decision

The product is a full-stack template with apps that write data back, modelled on
full-stack-fastapi-template. All of it is ordinary code in the user's project.

## Consequences

- Login, an API, OpenAPI docs and deployment are part of the product.
- The example app, in which store managers set sales targets, is how we prove that the framework
  works.
