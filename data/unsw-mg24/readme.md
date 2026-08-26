
# UNSW-MG24 Dataset for Intrusion Detection

**Authors:** Zhibo Zhang, Benjamin Turnbull, Shabnam Kasra Kermanshahi, Hemanshu Pota, Jiankun Hu.
**Date:** December, 2024.


## Introduction

UNSW-MG24 is a comprehensive Intrusion Detection System (IDS) dataset specifically designed for communications of realistic microgrid systems. This dataset was generated based on realistic microgrid testbeds and contains heterogeneous data sources, including synthesized benign network traffic from different campus departments, system call traces of normal processes, microgrid power measurements, and various attack activities. 

This dataset was collected from a realistic microgrid system at the Cyber Security Centre Laboratory, The University of New South Wales, Canberra. The dataset aims to address the lack of comprehensive IDS datasets for microgrid systems.

For more information on this work, including inspiration, development process and aims, please refer to our academic publication:
 - "UNSW-MG24: Cyberattack Dataset and AI-based Intrusion Detection for Microgrid Systems" submitted to IEEE Open Journal of the Computer Society.

## Testbed Environment

The experimental testbed consists of various microgrid devices from the LabVolt Series by Festo Didactic, virtual machines in VMWare, and GNS3 network emulator. Microgrid devices include two chopper/photovoltaic (PV) inverters, one power supply, one synchronous generator, one four-quadrant dynamometer, two filters, two data acquisitions and control interfaces (DACIs), and resistance loads, all managed through LVDAC Energy Management System (EMS) software and SCADA systems.



## Dataset Overview

### Network Traffic

 - **Benign Traffic**: Sythteic benign traffic was generated based on realistic network traffic caused by departmental behaviors (admin, teaching, and research) and Labvolt Festo microgrid controllers' network communications. Real benign traffic was collected from real microgrid controllers' network communications of the Festo LabVolt microgrid testbed in the laboratory.
 - **Malicious Traffic**: Includes data from cyberattacks such as DoS, DDoS, MITM, and ransomware attacks.
   
### System Call Traces
 - **Normal Traces**: Collected during regular operations, such as web browsing, file transfer, SCADA, and EMS software activities.
 - **Malicious Traces**: Generated during various attack scenarios, including backdoors, ransomware, and mimicry attacks.

### Power Measurements
 - **Benign Data**: Includes voltage, current, frequency, and motor speed measurements collected during microgrid operations.

### Pre and post processing
 - **Network Traffic**: Convert PCAP files to CSV using CICFlowMeter to extract flow features.
 - **System Calls**: Process raw logs using Python pandas to structure tabular data.
 - **Power Measurements**: Data is available in structured CSV format.

## Links to Tools Used
The following tools were used in the creation and processing of this work. 
 - [LVDAC-EMS](https://labvolt.festo.com/solutions/6_power_energy/98-9063-00_data_acquisition_and_control_interface)
- [SCADA-EMS](https://labvolt.festo.com/solutions/9_telecommunications/50-8973-00_scada_for_lvdac_emss)
- [GNS3](https://www.gns3.com/)
 - [Wireshark](https://www.wireshark.org/)
- [Kali Linux](https://www.kali.org/)
 - [Metasploitable](https://github.com/rapid7/metasploitable3)
- [Procmon](https://learn.microsoft.com/en-us/sysinternals/downloads/procmon)
 - [HoloWan](http://www.msytest.cn/en/HoloWAN_Ultra.html)
- [CICFlowmeter](https://github.com/ahlashkari/CICFlowMeter)
- [CentOS Linux](https://www.centos.org/)

## License
This dataset is licensed under the [Creative Commons Attribution 4.0 International License](https://creativecommons.org/licenses/by/4.0/).

## Thanks and Acknowledgements
This dataset was made possible thanks to the UNSW Research Infrastructure Scheme 2023 and Microgrid Security Testbed Project, which contributed to the purchase of the Labvolt Festo microgrid units, including two inverters, one power supply, one synchronous generator, one four-quadrant dynamometer, two filters, two DACIs, resistance loads, EMS software, and SCADA.


## Citation
If you use the UNSW-MG24 dataset, please cite:

Z. Zhang, B. Turnbull, S. K. Kermanshahi, H. Pota and J. Hu, "UNSW-MG24: A Heterogeneous Dataset for Cybersecurity Analysis in Realistic Microgrid Systems," in IEEE Open Journal of the Computer Society, vol. 6, pp. 543-553, 2025, doi: 10.1109/OJCS.2025.3564266.

## Contact

For more information about the datasets, please contact:
	**Name**: Zhibo Zhang
	**Institution**: School of Systems and Computing, University of New South Wales (UNSW), Canberra, Australia
	**Email** [zhibo.zhang3@unsw.edu.au](zhibo.zhang3@unsw.edu.au)

