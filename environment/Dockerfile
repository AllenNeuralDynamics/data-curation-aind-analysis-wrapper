ARG REGISTRY_HOST
FROM $REGISTRY_HOST/codeocean/mambaforge3:24.5.0-0-python3.12.4-ubuntu22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG GIT_ASKPASS
COPY git-ask-pass /

ENV DOCDB_HOST=api.allenneuraldynamics.org
ENV DOCDB_DATABASE=analysis
ENV DOCDB_COLLECTION=dynamic-foraging-nm
ENV CODEOCEAN_DOMAIN=codeocean.allenneuraldynamics.org
ENV CODEOCEAN_EMAIL=rachel.lee@alleninstitute.org
ENV ANALYSIS_BUCKET=aind-analysis-prod-o5171v/dynamic-foraging-nm

ENV AIND_NWB_UTILS_COMMIT=v0.2.10
ENV AIND_PAVLOVIAN_DATA_UTILS_COMMIT=6644373300a243f0ab0298d16d310ca14e62a8cd
ENV AIND_DYNAMIC_FORAGING_BASIC_ANALYSIS_COMMIT=v0.4.8
ENV AIND_DYNAMIC_FORAGING_DATA_UTILS_COMMIT=v0.1.62
ENV RACHEL_ANALYSIS_UTILS_COMMIT=2c4b835ef9a2d44ed0313c1d20449f7a95a90819
ENV AIND_BWNM_FIBER_DATA_CURATION_UTILS_COMMIT=ce300dad9809055f9d481a832358010984091d65


RUN --mount=type=secret,id=git-access-token \
    GIT_ACCESS_TOKEN="$(cat /run/secrets/git-access-token)" \
    pip install -U --no-cache-dir \
    aind-analysis-arch-result-access==1.0 \
    ipykernel==6.30.0 \
    pyarrow==25.0.1 \
    fastparquet==2025.12.0 \ 
    ipympl==0.9.6 \
    matplotlib==3.7.5 \
    numpy==1.26.4 \
    nbformat==5.10.4 \
    pandas==2.3.1 \
    plotly==5.24.1 \
    psutil==7.0.0 \
    pypdf2==3.0.1 \
    rupture==1.4.5 \
    analysis-pipeline-utils==0.2.7 \
    boto3==1.42.30 \
    pydantic-settings==2.9.1 \
    s3fs==2026.1.0 \
    codeocean==0.15.0 \
    scikit-learn==1.7.1 \
    scipy==1.16.0 \
    seaborn==0.13.2 \
    statsmodels==0.14.5 \
    xarray==2025.7.1 \
    zarr==2.18.6 \
    aind_hierarchical_bootstrap \
    -e git+https://github.com/AllenNeuralDynamics/aind-nwb-utils.git@${AIND_NWB_UTILS_COMMIT}#egg=aind_nwb_utils \
    -e git+https://github.com/AllenNeuralDynamics/aind-pavlovian-data-utils@${AIND_PAVLOVIAN_DATA_UTILS_COMMIT}#egg=aind-pavlovian-data-utils \
    -e git+https://github.com/AllenNeuralDynamics/aind-dynamic-foraging-basic-analysis.git@${AIND_DYNAMIC_FORAGING_BASIC_ANALYSIS_COMMIT}#egg=aind-dynamic-foraging-basic-analysis \
    -e git+https://github.com/AllenNeuralDynamics/aind-dynamic-foraging-data-utils.git@${AIND_DYNAMIC_FORAGING_DATA_UTILS_COMMIT}#egg=aind-dynamic-foraging-data-utils \
    -e git+https://github.com/AllenNeuralDynamics/rachel-analysis-utils@${RACHEL_ANALYSIS_UTILS_COMMIT}#egg=rachel-analysis-utils \
    -e git+https://github.com/AllenNeuralDynamics/aind-bwnm-fiber-data-curation-utils@${AIND_BWNM_FIBER_DATA_CURATION_UTILS_COMMIT}#egg=aind-bwnm-fiber-data-curation-utils

COPY postInstall /
RUN --mount=type=secret,id=secrets . /run/secrets/secrets \
    && /postInstall