---
hide:
 - toc
---
# Web-API

!!! Warning "Work in progress"

    The web-API is under active development and not yet complete: expect
    changes and missing features. The stable part of DESDEO is the
    [core-logic](../home/structure.md#the-core-logic), which can be used on its own.

The web-API makes DESDEO's core-logic available over HTTP and stores users,
problems, and interactive sessions in a database.

## Guides

- **[Running the web-API and web-GUI](../howtoguides/api_and_gui.md):** How to run the web-API and web-GUI locally
- **[Adding a solution description to a problem](../howtoguides/solution_descriptions.md):** How to make the web-GUI describe solutions in words
- **[Hosting on Kubernetes (old)](../howtoguides/kubernetes.md):** How to host a DESDEO web application on Kubernetes
- **[Deploying on OpenShift](../howtoguides/deploying_on_openshift.md):** How to deploy DESDEO on OpenShift/Kubernetes (Rahti example)

## OpenAPI reference

- The OpenAPI reference of the DESDEO web-API is available [here](./openapi.md).

## Database reference

- The database models (SQLModels) used in the web-API are documented [here](./models.md).
- The entity relations (ER) mapping of the database can be viewed [here](./relations.md).
