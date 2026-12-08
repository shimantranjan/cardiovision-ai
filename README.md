# CARDIOVISION AI

### AI-Powered Retinal Intelligence & Cardiovascular Risk Assessment

\<p align="center">
&#x20; \<strong>Transforming retinal imaging into intelligent, explainable healthcare insights.\</strong>
\</p>

\<p align="center">
&#x20; \<img src="[https://img.shields.io/badge/AI-Deep%20Learning-438BFF?style=for-the-badge](https://img.shields.io/badge/AI-Deep%20Learning-438BFF?style=for-the-badge)" />
&#x20; \<img src="[https://img.shields.io/badge/Computer%20Vision-Retinal%20Analysis-FF465B?style=for-the-badge](https://img.shields.io/badge/Computer%20Vision-Retinal%20Analysis-FF465B?style=for-the-badge)" />
&#x20; \<img src="[https://img.shields.io/badge/Explainable%20AI-Grad--CAM-35D9FF?style=for-the-badge](https://img.shields.io/badge/Explainable%20AI-Grad--CAM-35D9FF?style=for-the-badge)" />
&#x20; \<img src="[https://img.shields.io/badge/Status-Research%20Prototype-16A34A?style=for-the-badge](https://img.shields.io/badge/Status-Research%20Prototype-16A34A?style=for-the-badge)" />
\</p>

\<p align="center">
&#x20; \<a href="#overview">Overview\</a> •
&#x20; \<a href="#key-features">Features\</a> •
&#x20; \<a href="#architecture">Architecture\</a> •
&#x20; \<a href="#machine-learning-pipeline">ML Pipeline\</a> •
&#x20; \<a href="#model-evaluation">Evaluation\</a> •
&#x20; \<a href="#installation">Installation\</a> •
&#x20; \<a href="#documentation">Documentation\</a>
\</p>

---

## Overview

**CardioVision AI** is an AI-powered retinal image analysis platform designed to explore the relationship between retinal vascular characteristics and cardiovascular health.

The platform combines deep learning, computer vision, and Explainable AI (XAI) to analyze retinal fundus images and generate interpretable visual outputs.

By leveraging an EfficientNet-B0-based deep learning pipeline and Grad-CAM visualization, CardioVision AI provides an integrated environment for retinal image analysis, model inference, vascular visualization, prediction history, and report generation.

The project aims to investigate how accessible retinal imaging, combined with intelligent computational methods, could contribute to more informed and accessible healthcare assessment.

### The core idea

> A retinal image contains more than visual information. It offers an opportunity to investigate vascular characteristics through computational intelligence.

---

## Key Features

| Feature                 | Description                                                       |
| ----------------------- | ----------------------------------------------------------------- |
| Retinal Image Analysis  | Upload and process retinal fundus images.                         |
| Deep Learning Inference | EfficientNet-B0-based image classification.                       |
| Explainable AI          | Grad-CAM heatmaps for visual interpretation of model predictions. |
| Vascular Analysis       | Analyze and visualize retinal vascular structures.                |
| Prediction History      | Maintain previous analysis records using local persistence.       |
| PDF Reports             | Generate downloadable analysis reports.                           |
| Interactive Dashboard   | Centralized interface for accessing application functionality.    |
| Dual Theme Interface    | Light and dark application themes.                                |
| Responsive Design       | Desktop and mobile-friendly layouts.                              |
| Data Persistence        | SQLite-backed persistence for supported application records.      |

---

## Application Preview

\<!-- Replace these paths with actual screenshots from the repository. -->

\<p align="center">
&#x20; \<img src="docs/images/dashboard.png" width="90%" alt="CardioVision AI Dashboard"/>
\</p>

\<p align="center">
&#x20; \<em>CardioVision AI — Main Dashboard\</em>
\</p>

### Retinal analysis and explainability

\<p align="center">   \<img src="docs/images/retinal-analysis.png" width="46%" alt="Retinal Analysis"/>   \&nbsp;   \<img src="docs/images/gradcam.png" width="46%" alt="Grad-CAM Visualization"/> \</p>

### Application interface

\<p align="center">   \<img src="docs/images/vascular-analysis.png" width="46%" alt="Vascular Analysis"/>   \&nbsp;   \<img src="docs/images/report.png" width="46%" alt="Generated Report"/> \</p>

> Replace the sample image paths with actual screenshots. Do not include patient-identifiable retinal images or medical records in publicly accessible documentation.

---

## Problem Statement

Cardiovascular diseases represent a major global healthcare challenge. Early assessment, accessibility, and appropriate interpretation of health information remain important areas of healthcare research.

Traditional cardiovascular assessment can involve multiple clinical investigations, specialized equipment, and healthcare resources.

Retinal imaging offers a non-invasive way to observe the microvascular structures of the eye.

However, interpreting retinal images and extracting meaningful patterns can require specialized expertise.

CardioVision AI explores the application of artificial intelligence and computer vision to this problem through:

- Automated retinal image analysis.
- Deep learning-based classification.
- Visual interpretation using Explainable AI.
- Retinal vascular structure analysis.
- Organized prediction records and reporting.

## Proposed Solution

CardioVision AI provides an integrated platform that connects retinal image processing, deep learning inference, explainability, and vascular visualization.

The application follows this workflow:

1. **Image Input:** The user uploads a retinal fundus image.
2. **Preprocessing:** The image is prepared for model inference.
3. **AI Inference:** The trained EfficientNet-B0 model processes the image.
4. **Prediction:** The model generates its classification output.
5. **Explainability:** Grad-CAM generates a heatmap highlighting influential image regions.
6. **Vascular Analysis:** The platform provides its implemented retinal vascular analysis outputs.
7. **Result Management:** Analysis records can be accessed through prediction history.
8. **Report Generation:** The application generates PDF reports.

---

## Architecture

CardioVision AI follows a modular architecture separating the user interface, backend processing, machine learning inference, and persistence layers.

```mermaid
flowchart TB
    A["User"] --> B["Frontend Application"]

    B --> C["Backend API Layer"]

    C --> D["Image Processing Pipeline"]

    D --> E["EfficientNet-B0 Model"]

    E --> F["Prediction Output"]

    C --> G["Grad-CAM Explainability"]

    C --> H["Retinal Vascular Analysis"]

    F --> I["Result Processing"]

    G --> I
    H --> I

    I --> J["Prediction History"]

    I --> K["PDF Report Generation"]

    J --> L[("SQLite Persistence")]
```

### Architecture Components

| Layer             | Responsibility                                                        |
| ----------------- | --------------------------------------------------------------------- |
| Frontend          | User interaction, dashboard, image upload, and result visualization.  |
| Backend           | API handling, business logic, and coordination of processing modules. |
| Image Processing  | Input preparation and preprocessing.                                  |
| ML Inference      | EfficientNet-B0-based prediction.                                     |
| Explainability    | Grad-CAM visualization.                                               |
| Vascular Analysis | Retinal vascular image analysis.                                      |
| Persistence       | Storage of supported prediction and application records.              |
| Reporting         | PDF report generation.                                                |

---

## Machine Learning Pipeline

### 1. Dataset Preparation

The project underwent a dataset validation and audit process.

Reported dataset audit:

| Metric                                   |                    Result |
| ---------------------------------------- | ------------------------: |
| Patient records                          |                     2,903 |
| Retinal images                           |                     5,806 |
| Patients excluded after duplicate review |                         3 |
| Missing/corrupt/unreferenced images      | None reported after audit |

The validation process included:

- Image integrity checks.
- Duplicate review.
- Dataset consistency checks.
- Patient-level separation.
- Reproducible dataset splits.
- Keeping images from both eyes of the same patient together to reduce data leakage.

### 2. Image Preprocessing

Retinal images are processed before model inference.

The preprocessing stage prepares image inputs according to the model's configured input requirements.

Refer to the actual model configuration for input dimensions, normalization, and other preprocessing parameters.

### 3. Deep Learning Model

**Primary architecture: EfficientNet-B0**

EfficientNet-B0 is a convolutional neural network architecture used in the project's image classification pipeline.

The model is responsible for extracting image features and generating classification outputs.

Simplified pipeline:

```text
Retinal Fundus Image
         |
         v
Image Preprocessing
         |
         v
EfficientNet-B0
         |
         v
Feature Extraction
         |
         v
Classification Layer
         |
         v
Prediction Output
```

### 4. Explainable AI — Grad-CAM

Gradient-weighted Class Activation Mapping (Grad-CAM) provides visual explanations of model predictions.

It generates heatmaps that highlight image regions contributing to a particular model output.

Benefits:

- Provides visual interpretability.
- Helps inspect model attention.
- Supports qualitative examination of predictions.
- Makes model behavior easier to communicate.

Grad-CAM visualizations do not establish causal relationships or prove clinical reasoning.

### 5. Retinal Vascular Analysis

The application includes a retinal vascular analysis module for examining and visualizing vascular structures.

This module complements the image classification workflow by providing additional visual analysis capabilities.

Its outputs should be interpreted according to the actual implemented algorithms and their validation status.

---

## Model Evaluation

Model performance is an important part of CardioVision AI's development and validation process.

The following values are from the reported release audit.

### Held-out evaluation

| Metric                      |    Result |
| --------------------------- | --------: |
| Held-out ROC-AUC            | **0.705** |
| Held-out specificity        |  **4.7%** |
| Separate validation ROC-AUC | **0.840** |

**Important distinction:** The 0.840 ROC-AUC is a validation result. It is not the held-out test ROC-AUC.

### Understanding the results

- **ROC-AUC:** Measures the model's ability to discriminate between classes across classification thresholds.
- **Specificity:** Measures the proportion of actual negative cases correctly identified as negative.
- **Validation ROC-AUC:** Represents performance on the separate validation evaluation.

### Current limitation

The reported held-out specificity of 4.7% indicates a major limitation at the evaluated classification threshold.

This means the model incorrectly identifies approximately 95.3% of negative cases as positive at that threshold.

The current model therefore requires substantial improvement before any clinical use can be considered.

Future evaluation should focus on:

- Classification threshold calibration.
- Specificity improvement.
- Sensitivity-specificity trade-offs.
- Independent external validation.
- Generalization across different datasets.
- Clinical evaluation under appropriate research protocols.

---

## Application Modules

The current application includes multiple functional sections.

| Module               | Functionality                                  |
| -------------------- | ---------------------------------------------- |
| Dashboard            | Overview of application activity and analysis. |
| Image Upload         | Retinal fundus image input.                    |
| AI Analysis          | Model-based image inference.                   |
| Prediction Results   | Display of classification outputs.             |
| Grad-CAM             | Explainability heatmaps.                       |
| Vascular Analysis    | Retinal vascular visualization and analysis.   |
| Prediction History   | Access to previous analysis records.           |
| PDF Reports          | Generate and download analysis reports.        |
| Theme Settings       | Light and dark themes.                         |
| Responsive Interface | Desktop and mobile layouts.                    |

The release audit reports successful checks across all 10 application pages and eight presentation stages.

---

## Technology Stack

The project combines frontend engineering, backend processing, machine learning, and data persistence.

| Category           | Technology                        |
| ------------------ | --------------------------------- |
| Machine Learning   | TensorFlow / Keras implementation |
| Model Architecture | EfficientNet-B0                   |
| Explainable AI     | Grad-CAM                          |
| Backend            | Python-based application          |
| Frontend           | TypeScript-based frontend         |
| Database           | SQLite                            |
| Reporting          | PDF generation                    |
| Containerization   | Docker and Docker Compose         |
| Testing            | Python tests and frontend tests   |

> Framework names, versions, and exact dependency details should be taken from the current backend dependency files and frontend package manifest. This table intentionally avoids guessing unverified framework versions.

---

## Repository Structure

The following is a logical overview. Update directory names to match the actual repository.

```text
cardiovision-ai/
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── ...
│   ├── public/
│   └── package.json
│
├── backend/
│   ├── app/
│   ├── models/
│   ├── services/
│   ├── tests/
│   └── requirements.txt
│
├── docs/
│   ├── images/
│   ├── architecture/
│   └── RELEASE_AUDIT.md
│
├── docker-compose.yml
├── Dockerfile
├── .dockerignore
├── .gitignore
├── .env.example
└── README.md
```

---

## Installation

CardioVision AI can be explored using native development environments without requiring Docker.

### Prerequisites

Install the following:

- Git
- Python version supported by the backend dependencies.
- Node.js version supported by the frontend.
- npm
- A compatible Python package environment.

### 1. Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd cardiovision-ai
```

### 2. Backend Setup

Open a terminal:

```bash
cd backend
```

Create a virtual environment:

```bash
python3 -m venv .venv
```

Activate it on macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the backend environment variables using the provided `.env.example`.

Start the backend using the actual entry point and command configured in the project.

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Use the local URL printed by the frontend development server.

> Backend startup commands, ports, API base URLs, and required environment variables must match the current application configuration. Do not assume default ports.

---

## Docker Setup

Docker configuration is included to support reproducible application setup and easier onboarding for team members.

### Build and Run

After configuring the required environment variables:

```bash
docker compose up --build
```

Run services in the background:

```bash
docker compose up -d
```

Inspect running services:

```bash
docker compose ps
```

View logs:

```bash
docker compose logs -f
```

Stop services:

```bash
docker compose down
```

### Current Docker Verification Status

The Docker configuration was validated during the release audit. However, final image builds and container health verification remain pending.

The last reported blocker was a read-only Docker Desktop internal metadata database (`meta.db`) combined with insufficient available host storage.

Therefore:

- Docker configuration is included.
- Successful final image builds have not been established.
- Container startup and persistence remain unverified.

Do not interpret the presence of Docker configuration as proof of successful deployment.

---

## Testing & Quality Assurance

The latest reported application verification included:

| Test Category                             | Reported Result |
| ----------------------------------------- | --------------- |
| Python backend tests                      | 32 passed       |
| Frontend tests                            | 6 passed        |
| TypeScript checks                         | Passed          |
| Frontend production build                 | Passed          |
| Application page checks                   | 10 pages passed |
| Theme and responsive checks               | Passed          |
| Native ML inference                       | Passed          |
| Grad-CAM                                  | Passed          |
| Vascular analysis                         | Passed          |
| Prediction history and SQLite persistence | Passed          |
| PDF report generation                     | Passed          |
| Docker image builds                       | Blocked         |
| Final container health checks             | Blocked         |

These results represent the latest recorded release audit, not a guarantee that every environment will reproduce the same outcome.

---

## Security & Data Privacy

Healthcare-related information requires careful handling.

CardioVision AI should be used with appropriate privacy and security controls.

### Important guidelines

- Never commit API keys, access tokens, or credentials.
- Keep sensitive environment variables outside version control.
- Do not upload identifiable patient records to a public repository.
- Do not publish private retinal images or medical reports.
- Use appropriately authorized and de-identified research data.
- Restrict access to sensitive datasets.
- Review notebook outputs and Git history before public release.

A `.env.example` file should contain placeholder values only.

**Public repository publication does not automatically make a dataset safe to share.**

---

## Limitations

CardioVision AI is currently a research and development prototype.

Known limitations include:

1. The reported held-out ROC-AUC is 0.705.
2. The reported held-out specificity is only 4.7%.
3. The model requires further threshold calibration and evaluation.
4. Independent external validation has not been established by the current release audit.
5. Clinical safety and diagnostic effectiveness have not been established.
6. Final Docker container verification remains pending.

The application must not be used as a replacement for professional medical assessment.

---

## Future Scope

Potential future development directions include:

- Improving classification specificity.
- Optimizing model thresholds.
- Conducting external validation on independent datasets.
- Evaluating model robustness across different imaging conditions.
- Improving explainability and interpretation workflows.
- Enhancing retinal vascular analysis.
- Expanding evaluation and monitoring capabilities.
- Strengthening secure data management.
- Completing reproducible container deployment.
- Exploring integration with appropriate healthcare workflows after validation.

---

## Documentation

Project documentation and release information:

| Resource                | Description                                                  |
| ----------------------- | ------------------------------------------------------------ |
| `README.md`             | Project overview and setup guide.                            |
| `docs/RELEASE_AUDIT.md` | Latest release verification report.                          |
| `docs/`                 | Architecture, supporting documentation, and project visuals. |

Refer to the repository's actual files for detailed implementation and configuration information.

---

## Contributing

Contributions and technical feedback are welcome.

Suggested contribution workflow:

1. Fork or clone the repository.
2. Create a dedicated feature branch.
3. Implement your changes.
4. Run the relevant tests.
5. Review your changes for secrets and sensitive data.
6. Submit a pull request with a clear description.

Example:

```bash
git checkout -b feature/your-feature
git add .
git commit -m "feat: describe your change"
git push origin feature/your-feature
```

Please avoid committing datasets, private medical records, generated caches, or environment files.

---

## Disclaimer

CardioVision AI is an experimental research and software development project.

It is not a clinically validated medical device and is not intended to diagnose, treat, prevent, or predict cardiovascular disease for individual patients.

All predictions, visualizations, and analysis outputs are experimental and require appropriate independent clinical validation before any clinical application.

Medical decisions must always be made by qualified healthcare professionals.

---

## Project Information

**Project:** CardioVision AI

**Domain:** Healthcare Technology | Artificial Intelligence | Medical Image Analysis

**Core Areas:** Deep Learning | Computer Vision | Explainable AI | Retinal Vascular Analysis

**Project Type:** Research and Development Prototype

**Repository:** [GitHub Repository](YOUR_GITHUB_REPOSITORY_URL)

---

\<p align="center">   \<strong>CARDIOVISION AI\</strong> \</p>

\<p align="center">   \<em>See More. Understand Better. Explore Earlier Insights.\</em> \</p>

\<p align="center">
&#x20; Built with Artificial Intelligence, Computer Vision, and a vision for more accessible healthcare.
\</p>
