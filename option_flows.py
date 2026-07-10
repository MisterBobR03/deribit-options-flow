import pandas as pd
import numpy as np
import requests
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime, timedelta
from matplotlib.colors import LinearSegmentedColormap
import matplotlib.colors as mcolors
from tqdm import tqdm
import time
import requests

def fetch_crypto(crypto_name='BTC', batch_size=2000, timeframe='day', last_date=pd.to_datetime(0, unit='s')):
    """
    Fetches historical cryptocurrency data and returns a cleaned DataFrame.

    Parameters:
    - crypto_name: The symbol of the cryptocurrency (default 'BTC').
    - batch_size: The number of data points to fetch per request (default 2000).
    - timeframe: The timeframe for historical data points ('day', 'hour', etc.).

    Returns:
    - A pandas DataFrame of historical cryptocurrency data, cleaned and ready for analysis.
    """
    # Base URL for CryptoCompare API
    url = f'https://min-api.cryptocompare.com/data/v2/histo{timeframe}?fsym={crypto_name}&tsym=USD&limit={batch_size}'
    
    # Initialize an empty list to store data points
    data = []
    
    # Initialize the 'toTs' parameter with the current timestamp for the API query
    toTs = int(time.time())
    
    fetching=True
    # Loop to fetch data until the earliest timestamp or no data left
    while fetching:
        # Fetch the data
        response = requests.get(url + f'&toTs={toTs}').json()
        new_data = response['Data']['Data']
        
        first_new_date_df = pd.DataFrame(new_data)
        first_new_date_df['time'] = pd.to_datetime(first_new_date_df['time'], unit='s')
        first_new_date = first_new_date_df['time'].min()
        
        values = pd.DataFrame(new_data).close.sum()
        
        # Check if the sum of 'close' prices in the batch is 0 or batch is smaller than requested (indicating possible end of data)
        # or if the ealiest date in the data queried is before than the last_date in saved data
        if (last_date>first_new_date) or (len(new_data) < batch_size):
            if (values==0):
                fetching=False
            else:
                data.extend(new_data)
                fetching=False    # Break the loop if end of data is reached
        else:
            # update toTs to the timestamp of the earliest record in the current batch
            toTs = new_data[0]['time']
            data.extend(new_data)
        

    # Remove duplicates if any
    data = {entry['time']: entry for entry in data}
    data = sorted(data.values(), key=lambda x: x['time'])

    # Convert to DataFrame and process
    df = pd.DataFrame(data)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time',inplace=True)
    df=df[df.close!=0]
    
    df = df.drop(['conversionType','conversionSymbol'],axis=1)
    df.rename(columns={'high':'High',
                          'low':'Low',
                          'open':'Open',
                          'close':'Close',
                          'volumeto':'Volume'
                          },inplace=True)
    
    #TODO : DATA QUALITY, surtout pour les cryptos récentes 
    
    return df.dropna()


class HeatMap:
    """
    HeatMap class for visualizing option trade flows of an asset on Deribit.
    """
    def __init__(self, asset, lookback_hours):
        """
        Initializes the HeatMap class with the specified asset and lookback period.
        
        :param asset: The asset for which to generate the heatmap (BTC or ETH)
        :param lookback_hours: The number of hours to look back for trades
        """
        self.asset = asset.upper()
        self.lookback_hours = lookback_hours

    def _get_unix_timestamp(self, dt):
        """
        Converts a datetime object to a Unix timestamp in milliseconds.
        
        :param dt: Datetime object to convert
        :return: Unix timestamp in milliseconds
        """
        return int(dt.timestamp() * 1000)

    def _get_url(self, end_timestamp):
        """
        Constructs the API URL for fetching trade data.
        
        :param end_timestamp: Unix timestamp marking the end of the period for fetching trades
        :return: Constructed URL for the API request
        """
        url_template = ("https://history.deribit.com/api/v2/public/get_last_trades_by_currency?"
                        "currency={}&include_old=True&count=10000&kind=option&end_timestamp={}")
        return url_template.format(self.asset, end_timestamp)
    
    def _get_current_price(self):
        """
        Fetches the current index price of the asset.
        
        :return: Current index price of the asset
        """
        url = 'https://deribit.com/api/v2/public/get_index_price?index_name='+str(self.asset.lower()) + '_usd'
        x =  requests.get(url).json()
        return float(x['result']['index_price'])

    def get_data(self):
        """
        Fetches and stores trade data from the API using tqdm for progress tracking,
        and iteratively downloads data in 24-hour chunks.

        :return: DataFrame containing the fetched trade data
        """
        collected_data = []  # List to store dataframes of fetched trades

        end_datetime = datetime.utcnow()
        start_datetime = end_datetime - timedelta(hours=self.lookback_hours)
        current_datetime = end_datetime

        # Calculate the number of 24-hour periods in the lookback period
        period_hours = 24
        num_periods = (self.lookback_hours + period_hours - 1) // period_hours

        # Loop to fetch trades in 24-hour chunks
        for _ in tqdm(range(num_periods), desc="Fetching data"):
            start_chunk_datetime = max(current_datetime - timedelta(hours=period_hours), start_datetime)
            start_timestamp_unix = self._get_unix_timestamp(start_chunk_datetime)
            end_timestamp_unix = self._get_unix_timestamp(current_datetime)

            api_url = self._get_url(end_timestamp_unix)
            response = requests.get(api_url)
            trades_data = response.json().get('result', {}).get('trades', [])

            if not trades_data:
                print("No more trades to fetch.")
                break

            # Get timestamp of the last trade to update `current_datetime`
            last_trade_unix_timestamp = trades_data[-1]['timestamp']
            current_datetime = pd.to_datetime(last_trade_unix_timestamp, unit='ms')

            # Convert the trades to a DataFrame, convert timestamp to datetime, and store it
            df_trades = pd.DataFrame(trades_data)
            df_trades['timestamp'] = pd.to_datetime(df_trades['timestamp'], unit='ms')
            collected_data.append(df_trades)

            # Prepare for the next iteration
            current_datetime = start_chunk_datetime

        # Concatenate all collected DataFrames into one
        combined_data = pd.concat(collected_data)
        combined_data.reset_index(drop=True, inplace=True)
        combined_data.drop_duplicates(subset='trade_id', keep="last", inplace=True)

        # Filter trades to the lookback period and sort by timestamp
        filtered_data = combined_data[(combined_data['timestamp'] >= start_datetime) & (combined_data['timestamp'] <= end_datetime)]
        sorted_data = filtered_data.sort_values(by='timestamp')

        return sorted_data



    def clean_data(self, data):
        """
        Cleans and prepares the data for plotting.
        
        :param data: DataFrame containing the trade data
        :return: DataFrame with the required subset of cleaned trade data
        """
        # Split instrument_name into its components
        instrument_components = data['instrument_name'].str.split("-", expand=True)
        instrument_components.columns = ['underlying', 'maturity', 'strike', 'op_type']

        # Convert maturity to datetime and strike to integer
        instrument_components['maturity'] = pd.to_datetime(instrument_components['maturity'])
        instrument_components['strike'] = instrument_components['strike'].astype(float).astype(int)

        # Merge the split instrument components back into the original dataframe
        merged_data = pd.concat([data, instrument_components], axis=1)

        # Convert 'direction' to numerical values and calculate 'net_amount'
        merged_data['op_type'] = np.where(merged_data['op_type'] == 'C', 1, -1) 
        merged_data['call_or_put'] = np.where(merged_data['op_type'] == 1, 'Call', 'Put')
        merged_data['direction'] = np.where(merged_data['direction'] == 'sell', -1, 1)
        merged_data['net_amount'] = merged_data['direction'] * merged_data['amount']

        # Fill NaN in 'block_trade_id' and create 'block_trades' indicator
        merged_data['block_trade_id'] = merged_data['block_trade_id'].fillna('NAN')
        merged_data['block_trades'] = np.where(merged_data['block_trade_id'] != 'NAN', 1, 0)
    
        # Sort by 'maturity' and reset index
        sorted_data = merged_data.sort_values("maturity").reset_index(drop=True)
        
        # Filter for only block trades
        sorted_data = sorted_data[sorted_data.block_trades==1].reset_index(drop=True)

        # Return the specified subset of the dataframe
        return sorted_data[['timestamp', 'maturity', 'strike', 'net_amount','call_or_put']]    


    def plot_data(self):
        cleaned_data = self.clean_data(self.get_data())

        # Create pivot tables for calls and puts
        heatmap_data_calls = pd.pivot_table(
            cleaned_data[cleaned_data['call_or_put'] == 'Call'],
            values='net_amount',
            index=['maturity'],
            columns=['strike'],
            aggfunc=np.sum
        )

        heatmap_data_puts = pd.pivot_table(
            cleaned_data[cleaned_data['call_or_put'] == 'Put'],
            values='net_amount',
            index=['maturity'],
            columns=['strike'],
            aggfunc=np.sum
        )

                # Assurez-vous que les maturités sont uniformes entre les deux sets de données
        common_maturities = heatmap_data_calls.index.union(heatmap_data_puts.index)

        # Réindexer les données pour inclure toutes les maturités communes
        heatmap_data_calls = heatmap_data_calls.reindex(common_maturities).fillna(0)
        heatmap_data_puts = heatmap_data_puts.reindex(common_maturities).fillna(0)


        # Custom colormap
        cmap = LinearSegmentedColormap.from_list("custom_cmap", ["red", "white", "green"])
        norm = mcolors.TwoSlopeNorm(vmin=-max(heatmap_data_calls.max().max(), heatmap_data_puts.max().max()), vcenter=0, vmax=max(heatmap_data_calls.max().max(), heatmap_data_puts.max().max()))

        fig, (ax2, ax1) = plt.subplots(1, 2, figsize=(24, 10), sharey=True)

        sns.heatmap(heatmap_data_calls, ax=ax2, cmap=cmap, norm=norm, annot=True, fmt=".0f", cbar=True, linewidths=0.5, linecolor='grey')
        ax2.set_title('Calls')
        ax2.set_xlabel('Strike')
        ax2.set_ylabel('Maturity')

        sns.heatmap(heatmap_data_puts, ax=ax1, cmap=cmap, norm=norm, annot=True, fmt=".0f", cbar=True, linewidths=0.5, linecolor='grey')
        ax1.set_title('Puts')
        ax1.set_xlabel('Strike')
        ax1.set_ylabel('Maturity')
        
        # Calcul du prix actuel
        current_price = self._get_current_price()

        # Trouver la position la plus proche du prix actuel dans les axes des strikes
        closest_strike_location_calls = min(
            range(len(heatmap_data_calls.columns)),
            key=lambda i: abs(heatmap_data_calls.columns[i] - current_price)
        )

        closest_strike_location_puts = min(
            range(len(heatmap_data_puts.columns)),
            key=lambda i: abs(heatmap_data_puts.columns[i] - current_price)
        )

        # Ajouter une ligne verticale au subplot des Calls
        ax2.axvline(x=closest_strike_location_calls, color='blue', linestyle='--', linewidth=2)

        # Ajouter une ligne verticale au subplot des Puts
        ax1.axvline(x=closest_strike_location_puts, color='blue', linestyle='--', linewidth=2)


        plt.tight_layout()
        
        plt.show()

