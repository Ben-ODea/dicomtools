from pathlib import Path
from setuptools import setup, find_packages

# Long description from README if present; PyPI renders it as the project page.
_HERE = Path(__file__).parent
_README = _HERE / "README.md"
long_description = _README.read_text(encoding="utf-8") if _README.exists() else ""

setup(
    name="dicomtools",
    version="0.1.0",
    description="DICOM testing toolkit — SCU clients, SCP server, and security assessment utilities",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Ben-ODea",
    author_email="ben@benodea.com",
    url="https://github.com/Ben-ODea/dicomtools",
    license="Apache-2.0",
    packages=find_packages(exclude=["tests*"]),
    python_requires=">=3.12",
    install_requires=[
        "pynetdicom>=2.1.0",
        "pydicom>=2.4.0",
        "colorama>=0.4.6",
        "tabulate>=0.9.0",
    ],
    entry_points={
        "console_scripts": [
            "dicomtools = dicomtools.__main__:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "Intended Audience :: Healthcare Industry",
        "Intended Audience :: Information Technology",
        "License :: OSI Approved :: Apache Software License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3 :: Only",
        "Topic :: Scientific/Engineering :: Medical Science Apps.",
        "Topic :: Security",
        "Topic :: System :: Networking",
    ],
    keywords="dicom pacs medical imaging security pentest scu scp pynetdicom",
)
