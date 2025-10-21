# Vision One Cloud Security Cost Estimator

![TM Logo](../images/tm-logo.jpg)

## Overview

This tool is meant to be used as a license estimator for Trend Micro Vision One Cloud Security. It will help you to estimate the cost of your Vision One Cloud Security deployment based on the number of assets you have in your environment.

## Usage

In an Azure environment, it will use the Resource Manager to collect how many assets you have in your environment and will calculate the cost of the Vision One Cloud Security deployment based on the number of assets. To use the tool, you will need to have the Azure CLI installed and configured with the necessary permissions.

To run the tool, first you will need to install the dependecies by running the following command:

```bash
pip install -r requirements.txt
```

After that, you can run the tool by executing the following command:

```bash
python azure_count.py
```

The result will be the estimated cost of the Vision One Cloud Security deployment based on the number of assets in your environment.

![Azure](../images/azure.png)
