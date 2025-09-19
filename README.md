# Setup Environment For Running The Project

## Prerequisite
* docker
  - This is the software platform that runs and manages containers.
  - Download and install [instructions can be found here](https://docs.docker.com/engine/install/).

* docker-compose
  - This is a tool that runs on docker.
  - It is used for defining and running a multi-container Docker application.
  - Download and install [instructions can be found here](https://docs.docker.com/compose/install/)



# Running the project locally

1. Clone the repo:

    ```bash
    git clone git@github.com:sitati-elsis/zero_carbon_task.git
    ```

2. `cd` into the repo you have just cloned.

    ```bash
    cd zero_carbon_task/
    ```

3. Use the following command to run all the associated services for the project.

    ```bash
    docker compose up -d --build
    ```

4. To stop the running services and remove containers created by `docker-compose up`, together with their associated volumes run the following.

```bash
docker-compose down -v
```

