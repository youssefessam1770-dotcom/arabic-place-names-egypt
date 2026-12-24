# Arabic Place Names of Egypt

## 1. Project Overview

The **Arabic Place Names of Egypt** project aims to build a unified and structured gazetteer of Egyptian cities, towns, and villages.

The project combines data from multiple public sources to provide consistent Arabic and English place names, geographical coordinates, governorate information, population data, and alternative names.

The final dataset can support geographical applications, mapping systems, and place-name search.

## 2. Data Sources

The project uses three main data sources:

- **GeoNames:** Provides geographical records, coordinates, place identifiers, and alternative names.
- **Wikipedia:** Provides Egyptian city and town information, including Arabic names, governorates, and population data.
- **OpenStreetMap Nominatim:** Provides geocoding results and additional geographical information.

## 3. Project Workflow

The project follows an end-to-end data processing pipeline:

1. **Ingestion:** Collecting and preserving raw data from the selected sources.
2. **Profiling:** Exploring the datasets and evaluating data quality.
3. **Scraping and Text Processing:** Extracting Wikipedia information and processing Arabic place names.
4. **Cleaning and Matching:** Normalizing names, handling missing values, and identifying matching places across sources.
5. **Transformation:** Preparing structured datasets, alternate-name tables, and statistical summaries.
6. **Integration:** Combining records from different sources while preserving one-to-one matching relationships.
7. **Validation:** Running automated checks to verify data consistency and quality.
8. **Publishing:** Generating the final datasets and project reports.

## 4. Technologies Used

- Python
- Pandas
- Requests
- BeautifulSoup
- Streamlit
- GeoPandas
- Folium
- Plotly
- JSON / JSONL
- GeoJSON

## 5. Installation

Clone the repository:

```bash
git clone <REPOSITORY_URL>
cd <PROJECT_FOLDER>
```

Install the required dependencies:

```bash
pip install -r requirements.txt
```

## 6. Running the Project

Run the complete data pipeline:

```bash
python -m src.pipeline
```

Run the Streamlit application using the project's configured entry point.

## 7. Final Outputs

The project produces:

- `egypt_gazetteer.csv`: The final unified dataset of Egyptian places.
- `place_alternate_names.csv`: A separate table containing alternative place names.
- `data_dictionary.csv`: Documentation of the final dataset columns.
- Integration, cleaning, and validation reports.
- Interactive visualizations and an Egypt map.

The final published gazetteer contains **9,322 place records**, while the alternate-names table contains **50,419 records**.

## 8. API and Integration

The Nominatim API client follows rate-limiting requirements and uses timeouts, retries, and JSONL caching.

The integration stage combines GeoNames, Wikipedia, and Nominatim information while checking record relationships and preventing unintended row multiplication.

## 9. Validation

The project includes an automated validation suite consisting of 17 checks to assess data integrity, uniqueness, geographical constraints, and integration consistency.

## 10. Team Responsibilities

The project is developed by six team members with separate responsibilities:

- **Member 1:** Data ingestion and profiling.
- **Member 2:** API integration and Egypt map interface.
- **Member 3:** Web scraping and Arabic text processing.
- **Member 4:** Data cleaning and record matching.
- **Member 5:** Date processing, transformation, and visualizations.
- **Member 6:** Validation, publishing, configuration, and project documentation.

## 11. Limitations

- Data completeness and accuracy depend on the coverage of the original sources.
- Place names may have different spellings or transliterations across sources.
- Some matching candidates require manual review.
- Nominatim usage is subject to its public API usage policy.

## 12. Project Team

**Team 12 – Arabic Place Names of Egypt**

DSC 412 – Data Wrangling  
Winter 2026
